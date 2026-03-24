"""
Tests for the Analysis Agent.

These tests verify that the Analysis Agent can:
1. Initialize properly
2. Create tools correctly
3. Execute analytical queries
4. Handle different types of analysis requests
5. Generate chart configurations
"""

import pytest
import json
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from agents.analysis_agent import AnalysisAgent
from analytics_mcp_server import analytics_mcp_server
from mcp_server import mcp_server
from main import app

# Sample data for testing
SAMPLE_ORDERS_DATA = [
    {"id": 1, "customer_id": 101, "order_date": "2025-01-01", "total_amount": 150.0, "status": "completed"},
    {"id": 2, "customer_id": 102, "order_date": "2025-01-15", "total_amount": 200.0, "status": "completed"},
    {"id": 3, "customer_id": 103, "order_date": "2025-02-01", "total_amount": 175.0, "status": "completed"},
    {"id": 4, "customer_id": 104, "order_date": "2025-02-15", "total_amount": 225.0, "status": "completed"},
    {"id": 5, "customer_id": 105, "order_date": "2025-03-01", "total_amount": 300.0, "status": "completed"},
    {"id": 6, "customer_id": 106, "order_date": "2025-03-15", "total_amount": 350.0, "status": "completed"},
]

SAMPLE_SCHEMA = {
    "success": True,
    "schema": {
        "orders": [
            {"column": "id", "type": "INT", "nullable": False, "key": "PRI"},
            {"column": "customer_id", "type": "INT", "nullable": False, "key": "MUL"},
            {"column": "order_date", "type": "DATE", "nullable": False, "key": ""},
            {"column": "status", "type": "VARCHAR(20)", "nullable": False, "key": ""},
            {"column": "total_amount", "type": "DECIMAL(10,2)", "nullable": False, "key": ""},
            {"column": "shipping_cost", "type": "DECIMAL(10,2)", "nullable": True, "key": ""},
            {"column": "tax_amount", "type": "DECIMAL(10,2)", "nullable": True, "key": ""},
            {"column": "discount_amount", "type": "DECIMAL(10,2)", "nullable": True, "key": ""},
            {"column": "payment_method", "type": "VARCHAR(50)", "nullable": True, "key": ""},
            {"column": "created_at", "type": "TIMESTAMP", "nullable": False, "key": ""},
            {"column": "completed_at", "type": "TIMESTAMP", "nullable": True, "key": ""}
        ]
    },
    "error": None
}

SAMPLE_STATS_RESULT = {
    "success": True,
    "result": {
        "column": "total_amount",
        "group_by": None,
        "overall": {
            "count": 6,
            "mean": 233.33,
            "median": 212.5,
            "std": 75.28,
            "min": 150.0,
            "max": 350.0,
            "p25": 175.0,
            "p75": 300.0
        }
    },
    "error": None
}

SAMPLE_TREND_RESULT = {
    "success": True,
    "result": {
        "date_col": "order_date",
        "value_col": "total_amount",
        "period": "month",
        "direction": "up",
        "slope_per_period": 75.0,
        "r_squared": 0.97,
        "series": [
            {"period": "2025-01", "value": 175.0},
            {"period": "2025-02", "value": 200.0},
            {"period": "2025-03", "value": 325.0}
        ]
    },
    "error": None
}

SAMPLE_CHART_RESULT = {
    "success": True,
    "result": {
        "chart_type": "line",
        "title": "Monthly Revenue Trend",
        "plotly": {
            "data": [
                {
                    "x": ["2025-01", "2025-02", "2025-03"],
                    "y": [175.0, 200.0, 325.0],
                    "type": "line",
                    "name": "Revenue"
                }
            ],
            "layout": {
                "title": "Monthly Revenue Trend",
                "xaxis": {"title": "Month"},
                "yaxis": {"title": "Total Amount"}
            }
        },
        "fallback_table": [
            {"period": "2025-01", "value": 175.0},
            {"period": "2025-02", "value": 200.0},
            {"period": "2025-03", "value": 325.0}
        ]
    },
    "error": None
}

SAMPLE_OUTLIERS_RESULT = {
    "success": True,
    "result": {
        "column": "total_amount",
        "method": "iqr",
        "q1": 175.0,
        "q3": 300.0,
        "iqr": 125.0,
        "lower_fence": -12.5,
        "upper_fence": 487.5,
        "outlier_count": 0,
        "outlier_pct": 0.0,
        "outliers": []
    },
    "error": None
}

SAMPLE_FORECAST_RESULT = {
    "success": True,
    "result": {
        "historical": [
            {"period": "2025-01", "value": 175.0},
            {"period": "2025-02", "value": 200.0},
            {"period": "2025-03", "value": 325.0}
        ],
        "forecast": [
            {"period": "2025-04", "value": 400.0, "is_forecast": True},
            {"period": "2025-05", "value": 475.0, "is_forecast": True},
            {"period": "2025-06", "value": 550.0, "is_forecast": True}
        ],
        "method": "linear_regression",
        "confidence": "high"
    },
    "error": None
}

# Mock LangGraph agent response
MOCK_AGENT_RESPONSE = {
    "messages": [
        MagicMock(type="human", content="What is the average order amount?"),
        MagicMock(type="ai", content="I'll help you find the average order amount. Let me first check the schema to understand the data structure."),
        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
        MagicMock(type="ai", content="Now I'll query the orders table to get the order amounts."),
        MagicMock(type="tool", name="execute_sql", content=json.dumps({
            "success": True,
            "data": SAMPLE_ORDERS_DATA,
            "error": None
        })),
        MagicMock(type="ai", content="Now I'll compute the statistics for the total_amount column."),
        MagicMock(type="tool", name="compute_stats", content=json.dumps(SAMPLE_STATS_RESULT)),
        MagicMock(type="ai", content="Based on the analysis, the average order amount is $233.33. The median is $212.50, with a minimum of $150.00 and a maximum of $350.00.")
    ],
    "output": "Based on the analysis, the average order amount is $233.33. The median is $212.50, with a minimum of $150.00 and a maximum of $350.00.",
    "analysis_data": SAMPLE_STATS_RESULT["result"]
}

@pytest.fixture
def mock_mcp_server():
    """Mock the MCP server for testing"""
    with patch('agents.analysis_agent.mcp_server') as mock_mcp:
        # Mock get_schema
        mock_mcp.get_schema.return_value = SAMPLE_SCHEMA
        
        # Mock execute_query
        mock_mcp.execute_query.return_value = {
            "success": True,
            "data": SAMPLE_ORDERS_DATA,
            "error": None
        }
        
        yield mock_mcp

@pytest.fixture
def mock_analytics_mcp_server():
    """Mock the Analytics MCP server for testing"""
    with patch('agents.analysis_agent.analytics_mcp_server') as mock_analytics:
        # Mock compute_stats
        mock_analytics.compute_stats.return_value = SAMPLE_STATS_RESULT
        
        # Mock compute_trend
        mock_analytics.compute_trend.return_value = SAMPLE_TREND_RESULT
        
        # Mock compute_forecast
        mock_analytics.compute_forecast.return_value = SAMPLE_FORECAST_RESULT
        
        # Mock detect_outliers
        mock_analytics.detect_outliers.return_value = SAMPLE_OUTLIERS_RESULT
        
        # Mock generate_chart
        mock_analytics.generate_chart.return_value = SAMPLE_CHART_RESULT
        
        yield mock_analytics

@pytest.fixture
def mock_agent_executor():
    """Mock the LangGraph agent executor"""
    with patch('agents.analysis_agent.create_react_agent') as mock_create_agent:
        # Create a mock agent executor
        mock_executor = MagicMock()
        
        # create_react_agent is called with (model=, tools=, prompt=) → returns the executor.
        # The executor is then called via executor.invoke({"messages": [HumanMessage(content=query)]}).
        # So mock_invoke receives a dict {"messages": [...]}.
        def mock_invoke(state_dict):
            # Extract the human query from the messages list
            messages = state_dict.get("messages", [])
            query_text = ""
            for msg in messages:
                content = msg.content if hasattr(msg, "content") else str(msg)
                if content:
                    query_text = content.lower()
                    break

            if "average order amount" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="What is the average order amount?"),
                        MagicMock(type="ai", content="I'll help you find the average order amount."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps({
                            "success": True,
                            "data": SAMPLE_ORDERS_DATA,
                            "error": None
                        })),
                        MagicMock(type="tool", name="compute_stats", content=json.dumps(SAMPLE_STATS_RESULT)),
                        MagicMock(type="ai", content="Based on the analysis, the average order amount is $233.33.")
                    ],
                }
            elif "trend" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="What is the trend in monthly order amounts?"),
                        MagicMock(type="ai", content="I'll analyze the trend in monthly order amounts."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps({
                            "success": True,
                            "data": SAMPLE_ORDERS_DATA,
                            "error": None
                        })),
                        MagicMock(type="tool", name="compute_trend", content=json.dumps(SAMPLE_TREND_RESULT)),
                        MagicMock(type="tool", name="generate_chart", content=json.dumps(SAMPLE_CHART_RESULT)),
                        MagicMock(type="ai", content="The monthly order amount shows an upward trend.")
                    ],
                }
            elif "forecast" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="Forecast the order amounts for the next 3 months"),
                        MagicMock(type="ai", content="I'll forecast the order amounts for the next 3 months."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps({
                            "success": True,
                            "data": SAMPLE_ORDERS_DATA,
                            "error": None
                        })),
                        MagicMock(type="tool", name="compute_forecast", content=json.dumps(SAMPLE_FORECAST_RESULT)),
                        MagicMock(type="tool", name="generate_chart", content=json.dumps(SAMPLE_CHART_RESULT)),
                        MagicMock(type="ai", content="Based on the historical data, the forecast for the next 3 months is...")
                    ],
                }
            elif "outlier" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="Are there any outliers in order amounts?"),
                        MagicMock(type="ai", content="I'll check for outliers in the order amounts."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps({
                            "success": True,
                            "data": SAMPLE_ORDERS_DATA,
                            "error": None
                        })),
                        MagicMock(type="tool", name="detect_outliers", content=json.dumps(SAMPLE_OUTLIERS_RESULT)),
                        MagicMock(type="ai", content="Based on the IQR method, there are no outliers in the order amounts.")
                    ],
                }
            else:
                # Default response for error handling test
                raise Exception("Test error")

        # Set the side effect for the invoke method
        mock_executor.invoke.side_effect = mock_invoke

        # Return the mock executor
        mock_create_agent.return_value = mock_executor
        yield mock_executor

class TestAnalysisAgent:
    """Test suite for the Analysis Agent"""
    
    def test_initialization(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test that the Analysis Agent initializes correctly"""
        agent = AnalysisAgent()
        
        # Check that the agent has the expected attributes
        assert hasattr(agent, 'llm')
        assert hasattr(agent, 'tools')
        assert hasattr(agent, 'agent_executor')
        
        # Check that the correct number of tools were created
        assert len(agent.tools) == 7  # 2 DB tools + 5 analytics tools
    
    def test_create_tools(self, mock_mcp_server, mock_analytics_mcp_server):
        """Test that the tools are created correctly"""
        agent = AnalysisAgent()
        tools = agent.tools
        
        # Check that all required tools are present
        tool_names = [tool.name for tool in tools]
        assert "get_schema" in tool_names
        assert "execute_sql" in tool_names
        assert "compute_stats" in tool_names
        assert "compute_trend" in tool_names
        assert "compute_forecast" in tool_names
        assert "detect_outliers" in tool_names
        assert "generate_chart" in tool_names
    
    def test_run_stats_query(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test running a statistics query"""
        agent = AnalysisAgent()
        result = agent.run("What is the average order amount?")

        # Check the result structure; the agent parses analysis_data from tool messages
        assert result['success'] is True
        assert 'output' in result
        assert 'analysis_data' in result
        assert 'full_trace' in result
    
    def test_run_trend_query(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test running a trend analysis query"""
        # Update the mock response for a trend query
        mock_agent_executor.invoke.return_value = {
            "messages": [
                MagicMock(type="human", content="What is the trend in monthly order amounts?"),
                MagicMock(type="ai", content="I'll analyze the trend in monthly order amounts."),
                MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                MagicMock(type="tool", name="execute_sql", content=json.dumps({
                    "success": True,
                    "data": SAMPLE_ORDERS_DATA,
                    "error": None
                })),
                MagicMock(type="tool", name="compute_trend", content=json.dumps(SAMPLE_TREND_RESULT)),
                MagicMock(type="tool", name="generate_chart", content=json.dumps(SAMPLE_CHART_RESULT)),
                MagicMock(type="ai", content="The monthly order amount shows an upward trend with a slope of $75.00 per month. The trend is very strong with an r-squared value of 0.97.")
            ],
            "output": "The monthly order amount shows an upward trend with a slope of $75.00 per month. The trend is very strong with an r-squared value of 0.97.",
            "analysis_data": SAMPLE_TREND_RESULT["result"],
            "chart_config": SAMPLE_CHART_RESULT["result"]
        }
        
        agent = AnalysisAgent()
        result = agent.run("What is the trend in monthly order amounts?")
        
        # Check the result structure
        assert result['success'] is True
        assert 'output' in result
        assert 'analysis_data' in result
        assert 'chart_config' in result
        assert 'full_trace' in result
    
    def test_run_forecast_query(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test running a forecast query"""
        # Update the mock response for a forecast query
        mock_agent_executor.invoke.return_value = {
            "messages": [
                MagicMock(type="human", content="Forecast the order amounts for the next 3 months"),
                MagicMock(type="ai", content="I'll forecast the order amounts for the next 3 months."),
                MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                MagicMock(type="tool", name="execute_sql", content=json.dumps({
                    "success": True,
                    "data": SAMPLE_ORDERS_DATA,
                    "error": None
                })),
                MagicMock(type="tool", name="compute_forecast", content=json.dumps(SAMPLE_FORECAST_RESULT)),
                MagicMock(type="tool", name="generate_chart", content=json.dumps(SAMPLE_CHART_RESULT)),
                MagicMock(type="ai", content="Based on the historical data, the forecast for the next 3 months is: April: $400.00, May: $475.00, June: $550.00. The forecast has high confidence with an r-squared value of 0.97.")
            ],
            "output": "Based on the historical data, the forecast for the next 3 months is: April: $400.00, May: $475.00, June: $550.00. The forecast has high confidence with an r-squared value of 0.97.",
            "analysis_data": SAMPLE_FORECAST_RESULT["result"],
            "chart_config": SAMPLE_CHART_RESULT["result"]
        }
        
        agent = AnalysisAgent()
        result = agent.run("Forecast the order amounts for the next 3 months")
        
        # Check the result structure
        assert result['success'] is True
        assert 'output' in result
        assert 'analysis_data' in result
        assert 'chart_config' in result
        assert 'full_trace' in result
    
    def test_run_outliers_query(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test running an outliers detection query"""
        # Update the mock response for an outliers query
        mock_agent_executor.invoke.return_value = {
            "messages": [
                MagicMock(type="human", content="Are there any outliers in order amounts?"),
                MagicMock(type="ai", content="I'll check for outliers in the order amounts."),
                MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                MagicMock(type="tool", name="execute_sql", content=json.dumps({
                    "success": True,
                    "data": SAMPLE_ORDERS_DATA,
                    "error": None
                })),
                MagicMock(type="tool", name="detect_outliers", content=json.dumps(SAMPLE_OUTLIERS_RESULT)),
                MagicMock(type="ai", content="Based on the IQR method, there are no outliers in the order amounts. The data falls within the expected range.")
            ],
            "output": "Based on the IQR method, there are no outliers in the order amounts. The data falls within the expected range.",
            "analysis_data": SAMPLE_OUTLIERS_RESULT["result"]
        }
        
        agent = AnalysisAgent()
        result = agent.run("Are there any outliers in order amounts?")
        
        # Check the result structure
        assert result['success'] is True
        assert 'output' in result
        assert 'analysis_data' in result
        assert 'full_trace' in result
    
    def test_error_handling(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test that errors are handled correctly"""
        # Make the agent executor raise an exception
        mock_agent_executor.invoke.side_effect = Exception("Test error")
        
        agent = AnalysisAgent()
        result = agent.run("What is the average order amount?")
        
        # Check that the error is captured correctly
        assert result['success'] is False
        assert 'error' in result
        assert result['error'] == "Test error"

    def test_analyze_endpoint(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test the /analyze endpoint"""
        # Create a test client
        client = TestClient(app)
        
        # Mock the trace_analysis_run function
        with patch('main.trace_analysis_run') as mock_trace:
            # Configure the mock to return a result with chart_config and analysis_data
            mock_trace.return_value = {
                'final_answer': {
                    'type': 'chart',
                    'data': SAMPLE_CHART_RESULT['result'],
                    'metadata': SAMPLE_TREND_RESULT['result'],
                    'text': 'The monthly order amount shows an upward trend with a slope of $75.00 per month.'
                },
                'success': True
            }
            
            # Make a request to the endpoint
            response = client.post(
                "/analyze",
                json={"query": "What is the trend in monthly order amounts?"}
            )
            
            # Check that the response is successful
            assert response.status_code == 200
            
            # Check the response structure
            data = response.json()
            assert data['success'] is True
            assert isinstance(data['answer'], dict)
            assert data['answer'].get('text') == 'The monthly order amount shows an upward trend with a slope of $75.00 per month.'
            assert 'chart_config' in data
            assert 'analysis_metadata' in data
            assert 'trace_id' in data
            
            # Verify the chart_config matches the expected result
            assert data['chart_config'] == SAMPLE_CHART_RESULT['result']
            
            # Verify the analysis_metadata matches the expected result
            assert data['analysis_metadata'] == SAMPLE_TREND_RESULT['result']
            
            # Verify trace_analysis_run was called with the correct query
            mock_trace.assert_called_once_with("What is the trend in monthly order amounts?")
    
    def test_analyze_endpoint_with_context(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test the /analyze endpoint with context"""
        # Create a test client
        client = TestClient(app)
        
        # Mock the trace_analysis_run function
        with patch('main.trace_analysis_run') as mock_trace:
            # Configure the mock to return a result
            mock_trace.return_value = {
                'final_answer': {
                    'type': 'chart',
                    'data': SAMPLE_CHART_RESULT['result'],
                    'metadata': SAMPLE_TREND_RESULT['result'],
                    'text': 'The analysis result with context'
                },
                'success': True
            }
            
            # Make a request to the endpoint with context
            response = client.post(
                "/analyze",
                json={
                    "query": "What is the trend in monthly order amounts?",
                    "context": {"table": "orders", "filter": "status='completed'"}
                }
            )
            
            # Check that the response is successful
            assert response.status_code == 200
            
            # Check the response structure
            data = response.json()
            assert data['success'] is True
            assert isinstance(data['answer'], dict)
            assert data['answer'].get('text') == 'The analysis result with context'
            
            # Verify trace_analysis_run was called with the correct query
            mock_trace.assert_called_once_with("What is the trend in monthly order amounts?")
    
    def test_analyze_endpoint_error(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test the /analyze endpoint error handling"""
        # Create a test client
        client = TestClient(app)
        
        # Mock the trace_analysis_run function to raise an exception
        with patch('main.trace_analysis_run') as mock_trace:
            mock_trace.side_effect = Exception("Test error")
            
            # Make a request to the endpoint
            response = client.post(
                "/analyze",
                json={"query": "What is the trend in monthly order amounts?"}
            )
            
            # Check the response
            data = response.json()
            assert data['success'] is False
            # VULN-005 fix: the API must NOT expose raw exception messages to
            # callers.  Assert a generic error is returned instead.
            assert data['error'] is not None
            assert len(data['error']) > 0
            assert "Test error" not in data['error'], (
                "Raw exception message must never be returned to API clients"
            )
            assert 'trace_id' in data
