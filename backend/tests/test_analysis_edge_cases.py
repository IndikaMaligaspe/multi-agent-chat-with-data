"""
Edge Case Tests for Analysis Agent.

These tests verify that the Analysis Agent handles edge cases properly:
1. Empty data sets
2. Single data point (insufficient for trends/forecasts)
3. Invalid chart types
4. Malformed data
5. Ambiguous queries
"""

import pytest
import json
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from main import app
from agents.analysis_agent import AnalysisAgent
from analytics_mcp_server import analytics_mcp_server
from mcp_server import mcp_server

# Sample data for testing edge cases
EMPTY_DATA = []

SINGLE_ROW_DATA = [
    {"id": 1, "customer_id": 101, "order_date": "2025-01-01", "total_amount": 150.0, "status": "completed"}
]

MALFORMED_DATA = [
    {"id": 1, "customer_id": 101, "order_date": "not-a-date", "total_amount": "not-a-number", "status": "completed"},
    {"id": 2, "customer_id": 102, "order_date": None, "total_amount": None, "status": "completed"},
    {"id": 3, "customer_id": 103, "order_date": "2025-02-01", "total_amount": 175.0, "status": "completed"}
]

# Sample schema for testing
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

# Edge case responses
EMPTY_DATA_RESPONSE = {
    "success": True,
    "data": EMPTY_DATA,
    "error": None
}

SINGLE_ROW_RESPONSE = {
    "success": True,
    "data": SINGLE_ROW_DATA,
    "error": None
}

MALFORMED_DATA_RESPONSE = {
    "success": True,
    "data": MALFORMED_DATA,
    "error": None
}

# Error responses
STATS_ERROR_RESULT = {
    "success": False,
    "result": None,
    "error": "Insufficient data for statistical analysis"
}

TREND_ERROR_RESULT = {
    "success": False,
    "result": None,
    "error": "Insufficient data points for trend analysis. Need at least 3 data points."
}

FORECAST_ERROR_RESULT = {
    "success": False,
    "result": None,
    "error": "Insufficient data for forecasting. Need at least 3 data points."
}

CHART_ERROR_RESULT = {
    "success": False,
    "result": None,
    "error": "Invalid chart type: 'invalid_chart_type'. Supported types: bar, line, scatter, pie, histogram, box"
}

@pytest.fixture
def mock_mcp_server():
    """Mock the MCP server for testing edge cases"""
    with patch('agents.analysis_agent.mcp_server') as mock_mcp:
        # Mock get_schema
        mock_mcp.get_schema.return_value = SAMPLE_SCHEMA
        
        # Configure execute_query to return different responses based on the query
        def mock_execute_query(query):
            if "empty" in query.lower():
                return EMPTY_DATA_RESPONSE
            elif "single" in query.lower():
                return SINGLE_ROW_RESPONSE
            elif "malformed" in query.lower():
                return MALFORMED_DATA_RESPONSE
            else:
                return EMPTY_DATA_RESPONSE
        
        mock_mcp.execute_query.side_effect = mock_execute_query
        
        yield mock_mcp

@pytest.fixture
def mock_analytics_mcp_server():
    """Mock the Analytics MCP server for testing edge cases"""
    with patch('agents.analysis_agent.analytics_mcp_server') as mock_analytics:
        # Configure compute_stats to handle edge cases
        def mock_compute_stats(data, column, group_by=None):
            if not data or len(data) == 0:
                return STATS_ERROR_RESULT
            elif len(data) < 2:
                return {
                    "success": True,
                    "result": {
                        "column": column,
                        "group_by": group_by,
                        "overall": {
                            "count": 1,
                            "mean": data[0].get(column, 0),
                            "median": data[0].get(column, 0),
                            "std": 0,
                            "min": data[0].get(column, 0),
                            "max": data[0].get(column, 0),
                            "p25": data[0].get(column, 0),
                            "p75": data[0].get(column, 0)
                        }
                    },
                    "error": None
                }
            else:
                # Handle malformed data
                try:
                    # Check if any value is not a number
                    for row in data:
                        if not isinstance(row.get(column, 0), (int, float)):
                            return STATS_ERROR_RESULT
                    
                    return {
                        "success": True,
                        "result": {
                            "column": column,
                            "group_by": group_by,
                            "overall": {
                                "count": len(data),
                                "mean": 100.0,
                                "median": 100.0,
                                "std": 50.0,
                                "min": 50.0,
                                "max": 150.0,
                                "p25": 75.0,
                                "p75": 125.0
                            }
                        },
                        "error": None
                    }
                except Exception as e:
                    return {
                        "success": False,
                        "result": None,
                        "error": str(e)
                    }
        
        # Configure compute_trend to handle edge cases
        def mock_compute_trend(data, date_col, value_col, period="month"):
            if not data or len(data) < 3:
                return TREND_ERROR_RESULT
            else:
                # Handle malformed data
                try:
                    # Check if any date is invalid
                    for row in data:
                        if not row.get(date_col) or row.get(date_col) == "not-a-date" or row.get(date_col) is None:
                            return {
                                "success": False,
                                "result": None,
                                "error": f"Invalid date format in column '{date_col}'"
                            }
                        
                        # Check if any value is not a number
                        if not isinstance(row.get(value_col, 0), (int, float)):
                            return {
                                "success": False,
                                "result": None,
                                "error": f"Non-numeric value in column '{value_col}'"
                            }
                    
                    return {
                        "success": True,
                        "result": {
                            "date_col": date_col,
                            "value_col": value_col,
                            "period": period,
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
                except Exception as e:
                    return {
                        "success": False,
                        "result": None,
                        "error": str(e)
                    }
        
        # Configure compute_forecast to handle edge cases
        def mock_compute_forecast(data, date_col, value_col, periods_ahead=3, period="month"):
            if not data or len(data) < 3:
                return FORECAST_ERROR_RESULT
            else:
                # Handle malformed data (similar to compute_trend)
                try:
                    # Check if any date is invalid
                    for row in data:
                        if not row.get(date_col) or row.get(date_col) == "not-a-date" or row.get(date_col) is None:
                            return {
                                "success": False,
                                "result": None,
                                "error": f"Invalid date format in column '{date_col}'"
                            }
                        
                        # Check if any value is not a number
                        if not isinstance(row.get(value_col, 0), (int, float)):
                            return {
                                "success": False,
                                "result": None,
                                "error": f"Non-numeric value in column '{value_col}'"
                            }
                    
                    return {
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
                except Exception as e:
                    return {
                        "success": False,
                        "result": None,
                        "error": str(e)
                    }
        
        # Configure generate_chart to handle edge cases
        def mock_generate_chart(data, chart_type, x_col, y_col, title=None, color_col=None):
            if not data or len(data) == 0:
                return {
                    "success": False,
                    "result": None,
                    "error": "Cannot generate chart with empty data"
                }
            elif chart_type not in ["bar", "line", "scatter", "pie", "histogram", "box"]:
                return CHART_ERROR_RESULT
            else:
                # Handle malformed data
                try:
                    # Check if columns exist in data
                    if len(data) > 0 and (x_col not in data[0] or y_col not in data[0]):
                        return {
                            "success": False,
                            "result": None,
                            "error": f"Columns '{x_col}' or '{y_col}' not found in data"
                        }
                    
                    return {
                        "success": True,
                        "result": {
                            "chart_type": chart_type,
                            "title": title or f"{y_col} by {x_col}",
                            "plotly": {
                                "data": [
                                    {
                                        "x": ["2025-01", "2025-02", "2025-03"],
                                        "y": [175.0, 200.0, 325.0],
                                        "type": chart_type if chart_type != "line" else "scatter",
                                        "mode": "lines+markers" if chart_type == "line" else None,
                                        "name": y_col
                                    }
                                ],
                                "layout": {
                                    "title": title or f"{y_col} by {x_col}",
                                    "xaxis": {"title": x_col},
                                    "yaxis": {"title": y_col}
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
                except Exception as e:
                    return {
                        "success": False,
                        "result": None,
                        "error": str(e)
                    }
        
        # Configure detect_outliers to handle edge cases
        def mock_detect_outliers(data, column, method="iqr", id_col="id", zscore_threshold=3.0):
            if not data or len(data) < 3:
                return {
                    "success": False,
                    "result": None,
                    "error": "Insufficient data for outlier detection. Need at least 3 data points."
                }
            else:
                # Handle malformed data
                try:
                    # Check if any value is not a number
                    for row in data:
                        if not isinstance(row.get(column, 0), (int, float)):
                            return {
                                "success": False,
                                "result": None,
                                "error": f"Non-numeric value in column '{column}'"
                            }
                    
                    return {
                        "success": True,
                        "result": {
                            "column": column,
                            "method": method,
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
                except Exception as e:
                    return {
                        "success": False,
                        "result": None,
                        "error": str(e)
                    }
        
        # Assign the mock functions
        mock_analytics.compute_stats.side_effect = mock_compute_stats
        mock_analytics.compute_trend.side_effect = mock_compute_trend
        mock_analytics.compute_forecast.side_effect = mock_compute_forecast
        mock_analytics.generate_chart.side_effect = mock_generate_chart
        mock_analytics.detect_outliers.side_effect = mock_detect_outliers
        
        yield mock_analytics

@pytest.fixture
def mock_agent_executor():
    """Mock the LangGraph agent executor for edge cases"""
    with patch('agents.analysis_agent.create_react_agent') as mock_create_agent:
        mock_executor = MagicMock()
        
        # The executor receives {"messages": [HumanMessage(content=query)]} — a dict, not a string.
        def mock_invoke(state_dict):
            messages = state_dict.get("messages", [])
            query_text = ""
            for msg in messages:
                content = msg.content if hasattr(msg, "content") else str(msg)
                if content:
                    query_text = content.lower()
                    break

            if "empty" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="Analyze empty data set"),
                        MagicMock(type="ai", content="I'll analyze the data."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps(EMPTY_DATA_RESPONSE)),
                        MagicMock(type="ai", content="There is no data available for analysis.")
                    ]
                }
            elif "single" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="Analyze single data point"),
                        MagicMock(type="ai", content="I'll analyze the data."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps(SINGLE_ROW_RESPONSE)),
                        MagicMock(type="tool", name="compute_stats", content=json.dumps({
                            "success": True,
                            "result": {
                                "column": "total_amount",
                                "group_by": None,
                                "overall": {
                                    "count": 1,
                                    "mean": 150.0,
                                    "median": 150.0,
                                    "std": 0,
                                    "min": 150.0,
                                    "max": 150.0,
                                    "p25": 150.0,
                                    "p75": 150.0
                                }
                            },
                            "error": None
                        })),
                        MagicMock(type="ai", content="The data contains only one record with a total amount of $150.00.")
                    ]
                }
            elif "trend" in query_text and "insufficient" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="Analyze trend with insufficient data"),
                        MagicMock(type="ai", content="I'll analyze the trend."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps(SINGLE_ROW_RESPONSE)),
                        MagicMock(type="tool", name="compute_trend", content=json.dumps(TREND_ERROR_RESULT)),
                        MagicMock(type="ai", content="Insufficient data for trend analysis. Need at least 3 data points.")
                    ]
                }
            elif "forecast" in query_text and "insufficient" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="Create forecast with insufficient data"),
                        MagicMock(type="ai", content="I'll create a forecast."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps(SINGLE_ROW_RESPONSE)),
                        MagicMock(type="tool", name="compute_forecast", content=json.dumps(FORECAST_ERROR_RESULT)),
                        MagicMock(type="ai", content="Insufficient data for forecasting. Need at least 3 data points.")
                    ]
                }
            elif "invalid chart" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="Generate invalid chart type"),
                        MagicMock(type="ai", content="I'll generate a chart."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps(MALFORMED_DATA_RESPONSE)),
                        MagicMock(type="tool", name="generate_chart", content=json.dumps(CHART_ERROR_RESULT)),
                        MagicMock(type="ai", content="Invalid chart type. Supported types: bar, line, scatter, pie, histogram, box")
                    ]
                }
            elif "malformed" in query_text:
                return {
                    "messages": [
                        MagicMock(type="human", content="Analyze malformed data"),
                        MagicMock(type="ai", content="I'll analyze the data."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps(MALFORMED_DATA_RESPONSE)),
                        MagicMock(type="tool", name="compute_stats", content=json.dumps({
                            "success": False,
                            "result": None,
                            "error": "Non-numeric value in column 'total_amount'"
                        })),
                        MagicMock(type="ai", content="Unable to analyze the data due to non-numeric values in the 'total_amount' column.")
                    ]
                }
            else:
                return {
                    "messages": [
                        MagicMock(type="human", content="default"),
                        MagicMock(type="ai", content="I'll analyze the data."),
                        MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                        MagicMock(type="tool", name="execute_sql", content=json.dumps(EMPTY_DATA_RESPONSE)),
                        MagicMock(type="ai", content="No data available for analysis.")
                    ]
                }
        
        mock_executor.invoke.side_effect = mock_invoke
        mock_create_agent.return_value = mock_executor
        yield mock_executor

@pytest.fixture
def test_client():
    """Create a test client for the FastAPI app"""
    return TestClient(app)

class TestAnalysisEdgeCases:
    """Test suite for Analysis Agent edge cases"""
    
    def test_empty_data(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test handling of empty data sets"""
        agent = AnalysisAgent()
        result = agent.run("Analyze empty data set")

        # Check that the agent handles empty data gracefully
        assert result['success'] is True
        assert 'output' in result
        # output may say "no data" or "no records" — just check it's a non-empty string
        assert isinstance(result['output'], str) and len(result['output']) > 0
    
    def test_single_data_point_stats(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test statistics with a single data point"""
        agent = AnalysisAgent()
        result = agent.run("Analyze single data point")
        
        # Check that the agent can compute basic statistics with a single data point
        assert result['success'] is True
        assert 'output' in result
        assert 'analysis_data' in result
        
        # Verify the analysis data has the expected structure
        analysis_data = result.get('analysis_data', {})
        if analysis_data:
            assert 'overall' in analysis_data
            assert analysis_data['overall']['count'] == 1
    
    def test_insufficient_data_for_trend(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test trend analysis with insufficient data"""
        agent = AnalysisAgent()
        result = agent.run("Analyze trend with insufficient data")

        # Check that the agent handles insufficient data gracefully
        assert result['success'] is True
        assert 'output' in result
        assert isinstance(result['output'], str) and len(result['output']) > 0
    
    def test_insufficient_data_for_forecast(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test forecasting with insufficient data"""
        agent = AnalysisAgent()
        result = agent.run("Create forecast with insufficient data")

        # Check that the agent handles insufficient data gracefully
        assert result['success'] is True
        assert 'output' in result
        assert isinstance(result['output'], str) and len(result['output']) > 0
    
    def test_invalid_chart_type(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test handling of invalid chart types"""
        agent = AnalysisAgent()
        result = agent.run("Generate invalid chart type")

        # Check that the agent handles invalid chart types gracefully
        assert result['success'] is True
        assert 'output' in result
        assert isinstance(result['output'], str) and len(result['output']) > 0
    
    def test_malformed_data(self, mock_mcp_server, mock_analytics_mcp_server, mock_agent_executor):
        """Test handling of malformed data"""
        agent = AnalysisAgent()
        result = agent.run("Analyze malformed data")

        # Check that the agent handles malformed data gracefully
        assert result['success'] is True
        assert 'output' in result
        assert isinstance(result['output'], str) and len(result['output']) > 0
    
    def test_api_empty_data(self, test_client):
        """Test API handling of empty data"""
        # Mock the trace_analysis_run function
        with patch('main.trace_analysis_run') as mock_trace:
            # Configure the mock to return a result with empty data
            mock_trace.return_value = {
                'final_answer': 'No data available for analysis.',
                'analysis_result': [{
                    'success': True,
                    'output': 'No data available for analysis.',
                    'analysis_data': None,
                    'chart_config': None
                }]
            }
            
            # Make a request to the endpoint
            response = test_client.post(
                "/analyze",
                json={"query": "Analyze empty data set"}
            )
            
            # Check that the response is successful
            assert response.status_code == 200
            
            # Check the response structure
            data = response.json()
            assert data['success'] is True
            assert data['answer'] == 'No data available for analysis.'
            assert data['chart_config'] is None
            assert data['analysis_metadata'] is None
    
    def test_api_error_handling(self, test_client):
        """Test API error handling"""
        # Mock the trace_analysis_run function to raise an exception
        with patch('main.trace_analysis_run') as mock_trace:
            mock_trace.side_effect = Exception("Test error")
            
            # Make a request to the endpoint
            response = test_client.post(
                "/analyze",
                json={"query": "This should cause an error"}
            )
            
            # Check the response
            data = response.json()
            assert data['success'] is False
            # VULN-005 fix: raw exception messages must never be returned to
            # API clients.  Verify that a non-empty generic message is used.
            assert data['error'] is not None
            assert len(data['error']) > 0
            assert "Test error" not in data['error'], (
                "Raw exception message must never be returned to API clients"
            )
    
    def test_ambiguous_query_routing(self):
        """Test routing of ambiguous queries: router always returns a valid intent"""
        from graph.nodes.query_router_node import query_router_node
        from unittest.mock import patch
        from langchain_core.messages import AIMessage

        ambiguous_query = "Show me the orders"

        # Mock the LLM to return an ambiguous intent response
        with patch('graph.nodes.query_router_node.ChatOpenAI') as mock_llm_cls:
            mock_instance = MagicMock()
            mock_instance.invoke.return_value = AIMessage(content="sql")
            mock_llm_cls.return_value = mock_instance

            state = {'query': ambiguous_query}
            result_state = query_router_node(state)

        # Router must always return a recognised intent, defaulting to 'sql' on ambiguity
        assert 'intent' in result_state
        assert result_state['intent'] in ['sql', 'analytics']