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
from langchain_core.tools import Tool
from langgraph.prebuilt import create_react_agent
from mcp_server import mcp_server
from analytics_mcp_server import analytics_mcp_server
from typing import Dict, Any, List
import json
import time
from observability.logging import get_logger, log_with_props, log_execution_time, RequestContext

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
  - If a query returns 0 rows, say so clearly and suggest an alternative."""


class AnalysisAgent:
    """
    ReAct agent for analytical queries.
    Exposes the same .run(query) interface as SQLAgent.
    """
    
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
            Tool(
                name="compute_stats",
                func=compute_stats_with_logging,
                description="""Compute descriptive statistics for a numeric column.
                Input: JSON string with parameters:
                  - data_json: JSON string of data rows from execute_sql
                  - column: Name of the numeric column to analyze
                  - group_by: (Optional) Categorical column to stratify results
                Returns: JSON with statistics (count, mean, median, std, min, max, etc.)"""
            ),
            Tool(
                name="compute_trend",
                func=compute_trend_with_logging,
                description="""Fit a linear trend to time-series data.
                Input: JSON string with parameters:
                  - data_json: JSON string of data rows from execute_sql
                  - date_col: Column name with date/datetime strings
                  - value_col: Numeric column to trend
                  - period: Aggregation granularity (day, week, month, quarter)
                Returns: JSON with trend direction, slope, r-squared, and time series."""
            ),
            Tool(
                name="compute_forecast",
                func=compute_forecast_with_logging,
                description="""Forecast future values by extending a linear trend.
                Input: JSON string with parameters:
                  - data_json: JSON string of data rows from execute_sql
                  - date_col: Column name with date/datetime strings
                  - value_col: Numeric column to forecast
                  - periods_ahead: Number of periods to forecast (default: 3)
                  - period: Aggregation granularity (day, week, month, quarter)
                Returns: JSON with historical data, forecast points, and confidence level."""
            ),
            Tool(
                name="detect_outliers",
                func=detect_outliers_with_logging,
                description="""Detect outlier rows using IQR or z-score method.
                Input: JSON string with parameters:
                  - data_json: JSON string of data rows from execute_sql
                  - column: Name of the numeric column to analyze for outliers
                  - method: Detection method ("iqr" or "zscore")
                  - id_col: Column to use as identifier (default: "id")
                  - zscore_threshold: Z-score threshold for outliers (default: 3.0)
                Returns: JSON with outlier statistics and list of outlier rows."""
            ),
            Tool(
                name="generate_chart",
                func=generate_chart_with_logging,
                description="""Generate a Plotly chart configuration from data.
                Input: JSON string with parameters:
                  - data_json: JSON string of data rows from execute_sql
                  - chart_type: Type of chart (bar, line, scatter, pie, histogram, box)
                  - x_col: Column for x-axis
                  - y_col: Column for y-axis
                  - title: (Optional) Chart title
                  - color_col: (Optional) Column to use for color grouping
                Returns: JSON with Plotly chart configuration."""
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
            
            return {
                'success': True,
                'output': final_answer or "No answer generated",
                'analysis_data': analysis_data,
                'chart_config': chart_config,
                'full_trace': messages  # Useful for debugging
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
                'error': str(e)
            }
