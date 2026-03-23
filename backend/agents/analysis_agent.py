"""
AnalysisAgent
=============
ReAct agent for statistical analysis, trend detection, outlier identification,
and chart generation. Uses both database MCP tools and analytics MCP tools.

Tool execution order (typical):
  1. get_schema        → understand columns + types
  2. execute_sql       → fetch raw data (always a SELECT with useful columns)
  3. compute_stats     → compute statistics on fetched data
  4. compute_trend     → detect time-series trends
  5. detect_outliers   → flag anomalies
  6. generate_chart    → produce Plotly config for frontend rendering
"""

from langchain_openai import ChatOpenAI
from langchain_core.tools import Tool, StructuredTool
from langgraph.prebuilt import create_react_agent
from mcp_server import mcp_server
from analytics_mcp_server import analytics_mcp_server
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
import json
import time
from observability.logging import get_logger, log_with_props, log_execution_time, RequestContext
from agents.base_agent import BaseAgent
from agents.registry import register_agent

# Initialize logger
logger = get_logger(__name__)

# System prompt for the Analysis Agent
ANALYSIS_SYSTEM_PROMPT = """You are a data analysis expert. Your job is to answer analytical
questions about an e-commerce database by querying data and computing statistics.

DATABASE SCHEMA:
  categories(id, name, description, created_at)
  products(id, name, category_id, price, cost, stock_quantity, is_active, created_at)
    - numeric: price, cost, stock_quantity
    - profit_margin = price - cost
  customers(id, name, email, country, state, city, registration_date,
            customer_segment, lifetime_value, created_at)
    - numeric: lifetime_value
    - categorical: customer_segment (Premium|Regular|Budget), country
  orders(id, customer_id, order_date, status, total_amount, shipping_cost,
         tax_amount, discount_amount, payment_method, created_at, completed_at)
    - numeric: total_amount, shipping_cost, tax_amount, discount_amount
    - categorical: status (pending|completed|cancelled|refunded), payment_method
  order_items(id, order_id, product_id, quantity, unit_price, discount_percent, subtotal)
    - numeric: quantity, unit_price, discount_percent, subtotal

ANALYTICAL WORKFLOW:
  1. Call get_schema to confirm columns when uncertain.
  2. Call execute_sql with a SELECT that retrieves the data you need — always include
     an id column and filter to relevant rows (use WHERE status='completed' for revenue).
  3. Call one or more analytics tools on the returned rows:
     - compute_stats   → descriptive statistics for a numeric column
     - compute_trend   → time-series trend + direction
     - compute_forecast → future projections
     - detect_outliers → anomaly rows
     - generate_chart  → Plotly chart config
  4. Synthesise all tool results into a clear natural-language answer that includes
     key numbers, trends, and any chart config.

RULES:
  - Never invent numbers; always call execute_sql first.
  - Always pass the full list of SQL result rows to analytics tools — do not truncate.
  - Include the chart configuration JSON in your final answer so the frontend can render it.
  - If a query returns 0 rows, say so clearly and suggest an alternative.
  - Always SELECT raw unaggregated rows (no GROUP BY or aggregation in SQL). Let the analytics tools handle aggregation. When calling analytics tools, pass the EXACT column names as they appear in the execute_sql result."""

@register_agent("analytics")
class AnalysisAgent(BaseAgent):
    """
    ReAct agent for analytical queries.
    Exposes the same .run(query) interface as SQLAgent.
    """
    
    @property
    def name(self) -> str:
        """Registry key for this agent."""
        return "analytics"
    
    def __init__(self):
        """Initialize the Analysis Agent with LLM and tools"""
        logger.debug("Initializing Analysis Agent")
        
        start_time = time.time()
        try:
            # Initialize LLM - using GPT-4o for better reasoning capabilities
            model_name = "gpt-4o"
            logger.debug(f"Creating LLM instance with model: {model_name}")
            self.llm = ChatOpenAI(
                model=model_name,
                temperature=0  # Deterministic for analysis
            )
            
            # Create tools and agent
            self.tools = self._create_tools()
            self.agent_executor = self._create_agent()
            
            initialization_time = time.time() - start_time
            log_with_props(logger, "info", "Analysis Agent initialized successfully",
                          model=model_name,
                          initialization_time_ms=round(initialization_time * 1000, 2),
                          tool_count=len(self.tools))
                          
        except Exception as e:
            log_with_props(logger, "error", "Failed to initialize Analysis Agent",
                          error=str(e),
                          exc_info=True)
            raise
    
    def _create_tools(self) -> List[Tool]:
        """
        Create all tools: 2 DB tools + 5 analytics tools.
        Each tool wrapper follows the logging pattern from sql_agent.py.
        """
        logger.debug("Creating Analysis Agent tools")
        tools = []
        
        # --- DB tools (shared with SQLAgent) ---
        
        def get_schema_with_logging(table):
            request_id = RequestContext.get_request_id()
            log_with_props(logger, "info", "Executing get_schema tool",
                          tool="get_schema",
                          table=table,
                          request_id=request_id)
                          
            try:
                with log_execution_time(logger, "get_schema_execution"):
                    result = mcp_server.get_schema(table)
                
                # Log success with metadata
                log_with_props(logger, "info", "get_schema tool executed successfully",
                              tool="get_schema",
                              table=table,
                              success=result.get('success', False),
                              result_size=len(str(result)) if result else 0,
                              request_id=request_id)
                              
                return json.dumps(result)
            except Exception as e:
                # Log failure
                log_with_props(logger, "error", "get_schema tool execution failed",
                              tool="get_schema",
                              table=table,
                              error=str(e),
                              request_id=request_id,
                              exc_info=True)
                raise
        
        def execute_sql_with_logging(query):
            request_id = RequestContext.get_request_id()
            # Log query but be careful not to log sensitive data
            safe_query = query[:100] + "..." if len(query) > 100 else query
            log_with_props(logger, "info", "Executing SQL query",
                          tool="execute_sql",
                          query_preview=safe_query,
                          query_length=len(query),
                          request_id=request_id)
                          
            try:
                with log_execution_time(logger, "execute_sql_execution"):
                    result = mcp_server.execute_query(query)
                
                # Log success or failure
                success = result.get('success', False)
                if success:
                    row_count = len(result.get('data', [])) if 'data' in result else 0
                    log_with_props(logger, "info", "SQL query executed successfully",
                                  tool="execute_sql",
                                  success=success,
                                  row_count=row_count,
                                  query_type=query.strip().upper().split()[0] if query else "UNKNOWN",
                                  request_id=request_id)
                    
                    # Auto-inject column metadata to SQL result
                    if success and 'data' in result and len(result['data']) > 0:
                        # Convert keys() view object to a list of strings to ensure JSON serialization
                        result['available_columns'] = [str(key) for key in result['data'][0].keys()]
                        result['hint'] = f"Use these exact column names in analytics tools: {result['available_columns']}"
                        log_with_props(logger, "info", "Added column metadata to SQL result",
                                      column_count=len(result['available_columns']),
                                      request_id=request_id)
                else:
                    log_with_props(logger, "warning", "SQL query execution failed",
                                  tool="execute_sql",
                                  success=success,
                                  error=result.get('error', 'Unknown error'),
                                  request_id=request_id)
                
                return json.dumps(result)
            except Exception as e:
                # Log unexpected errors
                log_with_props(logger, "error", "execute_sql tool execution failed with exception",
                              tool="execute_sql",
                              error=str(e),
                              request_id=request_id,
                              exc_info=True)
                raise
        
        # --- Analytics tools ---
        
        def compute_stats_with_logging(data_json, column, group_by=""):
            request_id = RequestContext.get_request_id()
            log_with_props(logger, "info", "Computing statistics",
                          tool="compute_stats",
                          column=column,
                          group_by=group_by if group_by else None,
                          request_id=request_id)
            
            try:
                # Parse the JSON data
                data = json.loads(data_json)
                
                # Check if data is in the expected format from execute_sql
                if isinstance(data, dict) and 'data' in data:
                    data = data['data']
                
                if not isinstance(data, list):
                    raise ValueError("Data must be a list of dictionaries")
                
                log_with_props(logger, "info", "Processing data for statistics",
                              row_count=len(data),
                              request_id=request_id)
                
                with log_execution_time(logger, "compute_stats_execution"):
                    result = analytics_mcp_server.compute_stats(
                        data, 
                        column, 
                        group_by if group_by else None
                    )
                
                # Log success or failure
                success = result.get('success', False)
                if success:
                    log_with_props(logger, "info", "Statistics computed successfully",
                                  tool="compute_stats",
                                  column=column,
                                  group_by=group_by if group_by else None,
                                  request_id=request_id)
                else:
                    log_with_props(logger, "warning", "Statistics computation failed",
                                  tool="compute_stats",
                                  error=result.get('error', 'Unknown error'),
                                  request_id=request_id)
                
                return json.dumps(result)
            except Exception as e:
                log_with_props(logger, "error", "compute_stats tool execution failed",
                              tool="compute_stats",
                              column=column,
                              error=str(e),
                              request_id=request_id,
                              exc_info=True)
                raise
        
        def compute_trend_with_logging(data_json, date_col, value_col, period="month"):
            request_id = RequestContext.get_request_id()
            log_with_props(logger, "info", "Computing trend",
                          tool="compute_trend",
                          date_col=date_col,
                          value_col=value_col,
                          period=period,
                          request_id=request_id)
            
            try:
                # Parse the JSON data
                data = json.loads(data_json)
                
                # Check if data is in the expected format from execute_sql
                if isinstance(data, dict) and 'data' in data:
                    data = data['data']
                
                if not isinstance(data, list):
                    raise ValueError("Data must be a list of dictionaries")
                
                log_with_props(logger, "info", "Processing data for trend analysis",
                              row_count=len(data),
                              request_id=request_id)
                
                with log_execution_time(logger, "compute_trend_execution"):
                    result = analytics_mcp_server.compute_trend(
                        data, 
                        date_col, 
                        value_col, 
                        period
                    )
                
                # Log success or failure
                success = result.get('success', False)
                if success:
                    log_with_props(logger, "info", "Trend computed successfully",
                                  tool="compute_trend",
                                  date_col=date_col,
                                  value_col=value_col,
                                  direction=result.get('result', {}).get('direction'),
                                  request_id=request_id)
                else:
                    log_with_props(logger, "warning", "Trend computation failed",
                                  tool="compute_trend",
                                  error=result.get('error', 'Unknown error'),
                                  request_id=request_id)
                
                return json.dumps(result)
            except Exception as e:
                log_with_props(logger, "error", "compute_trend tool execution failed",
                              tool="compute_trend",
                              date_col=date_col,
                              value_col=value_col,
                              error=str(e),
                              request_id=request_id,
                              exc_info=True)
                raise
        
        def compute_forecast_with_logging(data_json, date_col, value_col, periods_ahead=3, period="month"):
            request_id = RequestContext.get_request_id()
            log_with_props(logger, "info", "Computing forecast",
                          tool="compute_forecast",
                          date_col=date_col,
                          value_col=value_col,
                          periods_ahead=periods_ahead,
                          period=period,
                          request_id=request_id)
            
            try:
                # Parse the JSON data
                data = json.loads(data_json)
                
                # Check if data is in the expected format from execute_sql
                if isinstance(data, dict) and 'data' in data:
                    data = data['data']
                
                if not isinstance(data, list):
                    raise ValueError("Data must be a list of dictionaries")
                
                log_with_props(logger, "info", "Processing data for forecast",
                              row_count=len(data),
                              request_id=request_id)
                
                with log_execution_time(logger, "compute_forecast_execution"):
                    result = analytics_mcp_server.compute_forecast(
                        data, 
                        date_col, 
                        value_col, 
                        int(periods_ahead), 
                        period
                    )
                
                # Log success or failure
                success = result.get('success', False)
                if success:
                    log_with_props(logger, "info", "Forecast computed successfully",
                                  tool="compute_forecast",
                                  date_col=date_col,
                                  value_col=value_col,
                                  confidence=result.get('result', {}).get('confidence'),
                                  request_id=request_id)
                else:
                    log_with_props(logger, "warning", "Forecast computation failed",
                                  tool="compute_forecast",
                                  error=result.get('error', 'Unknown error'),
                                  request_id=request_id)
                
                return json.dumps(result)
            except Exception as e:
                log_with_props(logger, "error", "compute_forecast tool execution failed",
                              tool="compute_forecast",
                              date_col=date_col,
                              value_col=value_col,
                              error=str(e),
                              request_id=request_id,
                              exc_info=True)
                raise
        
        def detect_outliers_with_logging(data_json, column, method="iqr", id_col="id", zscore_threshold=3.0):
            request_id = RequestContext.get_request_id()
            log_with_props(logger, "info", "Detecting outliers",
                          tool="detect_outliers",
                          column=column,
                          method=method,
                          id_col=id_col,
                          zscore_threshold=zscore_threshold if method == "zscore" else None,
                          request_id=request_id)
            
            try:
                # Parse the JSON data
                data = json.loads(data_json)
                
                # Check if data is in the expected format from execute_sql
                if isinstance(data, dict) and 'data' in data:
                    data = data['data']
                
                if not isinstance(data, list):
                    raise ValueError("Data must be a list of dictionaries")
                
                log_with_props(logger, "info", "Processing data for outlier detection",
                              row_count=len(data),
                              request_id=request_id)
                
                with log_execution_time(logger, "detect_outliers_execution"):
                    result = analytics_mcp_server.detect_outliers(
                        data, 
                        column, 
                        method, 
                        id_col, 
                        float(zscore_threshold)
                    )
                
                # Log success or failure
                success = result.get('success', False)
                if success:
                    outlier_count = result.get('result', {}).get('outlier_count', 0)
                    log_with_props(logger, "info", "Outliers detected successfully",
                                  tool="detect_outliers",
                                  column=column,
                                  method=method,
                                  outlier_count=outlier_count,
                                  request_id=request_id)
                else:
                    log_with_props(logger, "warning", "Outlier detection failed",
                                  tool="detect_outliers",
                                  error=result.get('error', 'Unknown error'),
                                  request_id=request_id)
                
                return json.dumps(result)
            except Exception as e:
                log_with_props(logger, "error", "detect_outliers tool execution failed",
                              tool="detect_outliers",
                              column=column,
                              method=method,
                              error=str(e),
                              request_id=request_id,
                              exc_info=True)
                raise
        
        def generate_chart_with_logging(data_json, chart_type, x_col, y_col, title="", color_col=None):
            request_id = RequestContext.get_request_id()
            log_with_props(logger, "info", "Generating chart",
                          tool="generate_chart",
                          chart_type=chart_type,
                          x_col=x_col,
                          y_col=y_col,
                          title=title if title else None,
                          color_col=color_col,
                          request_id=request_id)
            
            try:
                # Parse the JSON data
                data = json.loads(data_json)
                
                # Check if data is in the expected format from execute_sql
                if isinstance(data, dict) and 'data' in data:
                    data = data['data']
                
                if not isinstance(data, list):
                    raise ValueError("Data must be a list of dictionaries")
                
                log_with_props(logger, "info", "Processing data for chart generation",
                              row_count=len(data),
                              request_id=request_id)
                
                with log_execution_time(logger, "generate_chart_execution"):
                    result = analytics_mcp_server.generate_chart(
                        data, 
                        chart_type, 
                        x_col, 
                        y_col, 
                        title if title else None, 
                        color_col
                    )
                
                # Log success or failure
                success = result.get('success', False)
                if success:
                    log_with_props(logger, "info", "Chart generated successfully",
                                  tool="generate_chart",
                                  chart_type=chart_type,
                                  x_col=x_col,
                                  y_col=y_col,
                                  request_id=request_id)
                else:
                    log_with_props(logger, "warning", "Chart generation failed",
                                  tool="generate_chart",
                                  error=result.get('error', 'Unknown error'),
                                  request_id=request_id)
                
                return json.dumps(result)
            except Exception as e:
                log_with_props(logger, "error", "generate_chart tool execution failed",
                              tool="generate_chart",
                              chart_type=chart_type,
                              x_col=x_col,
                              y_col=y_col,
                              error=str(e),
                              request_id=request_id,
                              exc_info=True)
                raise
        
        # Pydantic schemas for StructuredTool args
        class ComputeStatsInput(BaseModel):
            data_json: str = Field(description="JSON string of the SQL result rows")
            column: str = Field(description="Name of the numeric column to compute stats on")
            group_by: Optional[str] = Field(default=None, description="Optional column name to group by")

        class ComputeTrendInput(BaseModel):
            data_json: str = Field(description="JSON string of the SQL result rows")
            date_col: str = Field(description="Name of the date/time column (e.g. 'order_date')")
            value_col: str = Field(description="Name of the numeric value column (e.g. 'total_amount')")
            period: Optional[str] = Field(default="month", description="Aggregation period: 'day', 'week', 'month', or 'year'")

        class ComputeForecastInput(BaseModel):
            data_json: str = Field(description="JSON string of the SQL result rows")
            date_col: str = Field(description="Name of the date/time column (e.g. 'order_date')")
            value_col: str = Field(description="Name of the numeric value column (e.g. 'total_amount')")
            periods_ahead: Optional[int] = Field(default=3, description="Number of future periods to forecast")
            period: Optional[str] = Field(default="month", description="Aggregation period: 'day', 'week', 'month', or 'year'")

        class DetectOutliersInput(BaseModel):
            data_json: str = Field(description="JSON string of the SQL result rows")
            column: str = Field(description="Name of the numeric column to check for outliers (e.g. 'total_amount')")
            method: Optional[str] = Field(default="iqr", description="Outlier detection method: 'iqr' or 'zscore'")
            id_col: Optional[str] = Field(default="id", description="Name of the ID column for identifying outlier rows")
            zscore_threshold: Optional[float] = Field(default=3.0, description="Z-score threshold for outlier detection (only used when method='zscore')")

        class GenerateChartInput(BaseModel):
            data_json: str = Field(description="JSON string of the data rows to visualize")
            chart_type: str = Field(description="Type of chart: 'line', 'bar', 'scatter', etc.")
            x_col: str = Field(description="Column name for the X axis (e.g. 'period' from trend result)")
            y_col: str = Field(description="Column name for the Y axis (e.g. 'value' from trend result)")
            title: Optional[str] = Field(default=None, description="Chart title")
            color_col: Optional[str] = Field(default=None, description="Optional column name for color grouping")

        # Create and return tools with logging wrappers
        tools = [
            # DB tools
            Tool(
                name="get_schema",
                func=get_schema_with_logging,
                description="""Get database schema information.
                Input: table name (string) or empty string for all tables.
                Returns: JSON with table structure including columns and types."""
            ),
            Tool(
                name="execute_sql",
                func=execute_sql_with_logging,
                description="""Execute a SQL query against the database.
                Input: A valid SQL SELECT query (string).
                Returns: JSON with success status and query results."""
            ),
            
            # Analytics tools
            StructuredTool.from_function(
                func=compute_stats_with_logging,
                name="compute_stats",
                description="""Compute descriptive statistics for a numeric column in your dataset.
                Use this tool to get statistical measures like mean, median, min, max, etc. for any numeric field.
                For revenue analysis, use 'total_amount' as the column parameter.""",
                args_schema=ComputeStatsInput
            ),
            StructuredTool.from_function(
                func=compute_trend_with_logging,
                name="compute_trend",
                description="""Analyze time-series trends in your data to identify patterns over time.
                For revenue trends, use 'order_date' as date_col and 'total_amount' as value_col.
                For monthly trends, use period='month'.
                This tool helps identify if metrics are increasing, decreasing, or stable over time.""",
                args_schema=ComputeTrendInput
            ),
            StructuredTool.from_function(
                func=compute_forecast_with_logging,
                name="compute_forecast",
                description="""Forecast future values based on historical time-series data.
                For revenue forecasting, use 'order_date' as date_col and 'total_amount' as value_col.
                Specify how many periods ahead to forecast with periods_ahead parameter.""",
                args_schema=ComputeForecastInput
            ),
            StructuredTool.from_function(
                func=detect_outliers_with_logging,
                name="detect_outliers",
                description="""Identify anomalous data points that deviate significantly from the norm.
                For revenue outliers, use 'total_amount' as the column parameter.
                This tool helps spot unusual transactions or values that may require investigation.""",
                args_schema=DetectOutliersInput
            ),
            StructuredTool.from_function(
                func=generate_chart_with_logging,
                name="generate_chart",
                description="""Create visualizations from your data for better insights.
                For time-series data like revenue trends, use chart_type='line', x_col='period' (from trend result),
                and y_col='value'. For comparing categories, use chart_type='bar'.""",
                args_schema=GenerateChartInput
            )
        ]
        
        return tools
    
    def _create_agent(self):
        """
        Create the Analysis agent using LangGraph's create_react_agent
        """
        request_id = RequestContext.get_request_id()
        logger.debug("Creating ReAct agent for Analysis execution")
        
        try:
            with log_execution_time(logger, "create_agent_execution"):
                # Create the ReAct agent using LangGraph
                agent_executor = create_react_agent(
                    model=self.llm,
                    tools=self.tools,
                    prompt=ANALYSIS_SYSTEM_PROMPT
                )
            
            log_with_props(logger, "info", "ReAct agent created successfully",
                          agent_type="create_react_agent",
                          tool_count=len(self.tools),
                          request_id=request_id)
            
            return agent_executor
            
        except Exception as e:
            log_with_props(logger, "error", "Failed to create ReAct agent",
                          error=str(e),
                          request_id=request_id,
                          exc_info=True)
            raise
    
    def run(self, query: str) -> Dict[str, Any]:
        """
        Execute analytical natural language query.
        
        Args:
            query: Natural language question about the database
            
        Returns:
            Dict with 'success', 'output', 'analysis_data', 'chart_config', 'full_trace'
        """
        request_id = RequestContext.get_request_id()
        
        log_with_props(logger, "info", "Executing analytical query with Analysis Agent",
                      query_length=len(query),
                      query_preview=query[:100] + "..." if len(query) > 100 else query,
                      request_id=request_id)
        
        start_time = time.time()
        try:
            # Invoke the agent with the user query
            with log_execution_time(logger, "analysis_agent_execution"):
                result = self.agent_executor.invoke({
                    "messages": [("user", query)]
                })
            
            # Log successful agent execution
            log_with_props(logger, "info", "Agent execution complete",
                          execution_time_ms=round((time.time() - start_time) * 1000, 2),
                          request_id=request_id)
            
            # Extract the final answer from the agent's response
            # The result contains all messages including agent's thoughts and final answer
            messages = result.get("messages", [])

            # Get the last AI message (the final answer)
            final_answer = None
            for msg in reversed(messages):
                if hasattr(msg, 'content') and msg.type == 'ai':
                    final_answer = msg.content
                    break
            
            # Extract chart_config from the last generate_chart tool result in the trace
            chart_config = None
            for msg in reversed(messages):
                if getattr(msg, 'type', '') == 'tool' and 'generate_chart' in getattr(msg, 'name', ''):
                    try:
                        tool_content = getattr(msg, 'content', '')
                        parsed_tool = json.loads(tool_content) if isinstance(tool_content, str) else tool_content
                        if isinstance(parsed_tool, dict) and parsed_tool.get('success') and 'result' in parsed_tool:
                            chart_config = parsed_tool['result']
                            log_with_props(logger, "info", "Extracted chart config from tool result",
                                          request_id=request_id,
                                          chart_type=chart_config.get('chart_type'))
                            break
                    except Exception as e:
                        log_with_props(logger, "debug", "Failed to extract chart config from tool result",
                                      request_id=request_id,
                                      error=str(e))
            
            # Extract analysis_data from the last analytics tool result in the trace
            analysis_data = None
            for msg in reversed(messages):
                if getattr(msg, 'type', '') == 'tool' and any(tool in getattr(msg, 'name', '')
                                                             for tool in ['compute_stats', 'compute_trend',
                                                                         'compute_forecast', 'detect_outliers']):
                    try:
                        tool_content = getattr(msg, 'content', '')
                        parsed_tool = json.loads(tool_content) if isinstance(tool_content, str) else tool_content
                        if isinstance(parsed_tool, dict) and parsed_tool.get('success') and 'result' in parsed_tool:
                            analysis_data = parsed_tool['result']
                            log_with_props(logger, "info", "Extracted analysis data from tool result",
                                          request_id=request_id,
                                          tool=getattr(msg, 'name', ''))
                            break
                    except Exception as e:
                        log_with_props(logger, "debug", "Failed to extract analysis data from tool result",
                                      request_id=request_id,
                                      error=str(e))
            
            # Log outcome
            log_with_props(logger, "info", "Analysis Agent produced final answer",
                          has_answer=bool(final_answer),
                          answer_length=len(final_answer) if final_answer else 0,
                          has_chart=bool(chart_config),
                          has_analysis_data=bool(analysis_data),
                          message_count=len(messages),
                          request_id=request_id)
            
            # Create a serializable version of messages for the full_trace
            serializable_messages = []
            for msg in messages:
                if hasattr(msg, 'to_dict'):
                    # If the message object has a to_dict method, use it
                    serializable_messages.append(msg.to_dict())
                else:
                    # Otherwise create a simple dict with type and content
                    serializable_messages.append({
                        'type': getattr(msg, 'type', 'unknown'),
                        'content': getattr(msg, 'content', ''),
                        'name': getattr(msg, 'name', '') if getattr(msg, 'type', '') == 'tool' else None
                    })
            
            return {
                'success': True,
                'output': final_answer or "No answer generated",
                'analysis_data': analysis_data,
                'chart_config': chart_config,
                'full_trace': serializable_messages,  # Serializable version of messages
                'error': None
            }
            
        except Exception as e:
            # Calculate total execution time even for failures
            execution_time = time.time() - start_time
            
            # Log the error
            log_with_props(logger, "error", "Analysis Agent execution failed",
                          error=str(e),
                          execution_time_ms=round(execution_time * 1000, 2),
                          query_preview=query[:100] + "..." if len(query) > 100 else query,
                          request_id=request_id,
                          exc_info=True)
            
            return {
                'success': False,
                'output': f"Error executing analysis: {str(e)}",
                'analysis_data': None,
                'chart_config': None,
                'error': str(e)
            }
