"""
Integration Tests for the Analysis Agent Workflow.

These tests verify the end-to-end functionality of the analysis agent workflow:
1. Query routing between SQL and analytics
2. End-to-end workflow for analytics queries
3. Chart configuration generation and validation
4. API endpoint functionality
5. Error handling and edge cases
"""

import pytest
import json
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from main import app
from graph.workflow import create_workflow, query_router_node
from observability.tracing import trace_agent_run, trace_analysis_run
from widget_formatter import WidgetFormatter

# Import sample data from test_analysis_agent.py
from test_analysis_agent import (
    SAMPLE_ORDERS_DATA,
    SAMPLE_SCHEMA,
    SAMPLE_STATS_RESULT,
    SAMPLE_TREND_RESULT,
    SAMPLE_CHART_RESULT,
    SAMPLE_OUTLIERS_RESULT,
    SAMPLE_FORECAST_RESULT
)

# Sample queries for testing
SQL_QUERIES = [
    "List all customers",
    "Show me the orders from January 2025",
    "How many orders do we have?",
    "What is the total number of products?",
    "Find customers who placed orders in February"
]

ANALYTICS_QUERIES = [
    "What is the trend in monthly revenue?",
    "Show me the distribution of order amounts",
    "Find outliers in order values",
    "Analyze the correlation between order amount and shipping cost",
    "Forecast sales for the next 3 months",
    "What is the average order value by customer segment?",
    "Generate a chart of monthly sales"
]

# Mock workflow state for testing
MOCK_WORKFLOW_STATE = {
    'query': '',
    'intent': '',
    'sql_result': [],
    'analysis_result': [],
    'validation_result': [],
    'final_answer': '',
    'errors': [],
    'feedback_score': 0,
    'feedback_message': "",
    'feedback_attempt': 0,
    'feedback_exceeded': False
}

@pytest.fixture
def mock_langgraph():
    """Mock the LangGraph workflow"""
    with patch('graph.workflow.StateGraph') as mock_graph:
        # Create mock graph instance
        mock_graph_instance = MagicMock()
        mock_graph.return_value = mock_graph_instance
        
        # Mock the compiled graph
        mock_compiled = MagicMock()
        mock_graph_instance.compile.return_value = mock_compiled
        mock_compiled.with_config.return_value = mock_compiled
        
        # Mock the invoke method
        mock_compiled.invoke.return_value = {
            'final_answer': {
                'type': 'chart',
                'data': SAMPLE_CHART_RESULT['result']['plotly'],
                'title': 'Monthly Revenue Trend'
            },
            'intent': 'analytics',
            'analysis_result': [{
                'success': True,
                'output': 'The monthly revenue shows an upward trend.',
                'analysis_data': SAMPLE_TREND_RESULT['result'],
                'chart_config': SAMPLE_CHART_RESULT['result']
            }]
        }
        
        yield mock_compiled

@pytest.fixture
def mock_llm_classification():
    """Mock the LLM for query classification"""
    with patch('langchain_openai.ChatOpenAI') as mock_llm:
        # Create a mock instance
        mock_instance = MagicMock()
        
        # Configure the mock to return different classifications based on the query
        def mock_invoke(prompt):
            query = prompt.split("Question: ")[-1].strip()
            
            # Check if the query is in our predefined lists
            if any(q.lower() in query.lower() for q in SQL_QUERIES):
                return MagicMock(content="sql")
            elif any(q.lower() in query.lower() for q in ANALYTICS_QUERIES):
                return MagicMock(content="analytics")
            else:
                return MagicMock(content="sql")  # Default to SQL
                
        mock_instance.invoke.side_effect = mock_invoke
        mock_llm.return_value = mock_instance
        
        yield mock_llm

@pytest.fixture
def test_client():
    """Create a test client for the FastAPI app"""
    return TestClient(app)

class TestIntegrationAnalysis:
    """Integration tests for the Analysis Agent workflow"""
    
    def test_query_router_classification(self, mock_llm_classification):
        """Test that the query router correctly classifies SQL and analytics queries"""
        # Test SQL queries
        for query in SQL_QUERIES:
            state = {'query': query}
            result_state = query_router_node(state)
            assert result_state['intent'] == 'sql', f"Query '{query}' should be classified as SQL"
        
        # Test analytics queries
        for query in ANALYTICS_QUERIES:
            state = {'query': query}
            result_state = query_router_node(state)
            assert result_state['intent'] == 'analytics', f"Query '{query}' should be classified as analytics"
    
    def test_workflow_routing(self, mock_langgraph, mock_llm_classification):
        """Test that the query router correctly classifies and intent is set in state"""
        # Test with a SQL query — verify router sets intent = 'sql'
        sql_query = "List all customers"
        state = {'query': sql_query}
        result_state = query_router_node(state)
        assert 'intent' in result_state
        assert result_state['intent'] == 'sql'

        # Test with an analytics query — verify router sets intent = 'analytics'
        analytics_query = "What is the trend in monthly revenue?"
        state = {'query': analytics_query}
        result_state = query_router_node(state)
        assert 'intent' in result_state
        assert result_state['intent'] == 'analytics'
    
    def test_chart_config_generation(self):
        """Test that chart configurations are correctly generated and validated"""
        # Test line chart configuration
        line_chart_data = SAMPLE_TREND_RESULT['result']['series']
        chart_config = {
            "chart_type": "line",
            "title": "Monthly Revenue Trend",
            "plotly": {
                "data": [
                    {
                        "x": [item["period"] for item in line_chart_data],
                        "y": [item["value"] for item in line_chart_data],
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
            "fallback_table": line_chart_data
        }
        
        # Format the chart config using WidgetFormatter
        formatted_chart = WidgetFormatter.format_as_chart(chart_config)
        
        # Verify the formatted chart has the correct structure
        assert formatted_chart['type'] == 'chart'
        assert 'data' in formatted_chart
        assert 'title' in formatted_chart
        assert 'fallback_table' in formatted_chart
        
        # Verify the chart data is correctly formatted
        assert formatted_chart['data'] == chart_config['plotly']
        assert formatted_chart['title'] == chart_config['title']
        assert formatted_chart['fallback_table'] == chart_config['fallback_table']
    
    def test_api_endpoint_query(self, test_client):
        """Test the /query endpoint with analytics queries"""
        # Mock the trace_agent_run function
        with patch('main.trace_agent_run') as mock_trace:
            # Configure the mock to return a result with chart_config
            mock_trace.return_value = {
                'final_answer': {
                    'type': 'chart',
                    'data': SAMPLE_CHART_RESULT['result']['plotly'],
                    'title': 'Monthly Revenue Trend'
                },
                'intent': 'analytics',
                'analysis_result': [{
                    'success': True,
                    'output': 'The monthly revenue shows an upward trend.',
                    'analysis_data': SAMPLE_TREND_RESULT['result'],
                    'chart_config': SAMPLE_CHART_RESULT['result']
                }]
            }
            
            # Make a request to the endpoint
            response = test_client.post(
                "/query",
                json={"query": "What is the trend in monthly revenue?"}
            )
            
            # Check that the response is successful
            assert response.status_code == 200
            
            # Check the response structure
            data = response.json()
            assert data['success'] is True
            assert data['answer']['type'] == 'chart'
            assert 'data' in data['answer']
            assert 'trace_id' in data
            
            # Verify trace_agent_run was called with the correct query
            mock_trace.assert_called_once()
    
    def test_api_endpoint_analyze(self, test_client):
        """Test the /analyze endpoint"""
        # Mock the trace_analysis_run function
        with patch('main.trace_analysis_run') as mock_trace:
            # Configure the mock to return a result with chart_config
            mock_trace.return_value = {
                'final_answer': {
                    'type': 'chart',
                    'data': SAMPLE_CHART_RESULT['result']['plotly'],
                    'title': 'Monthly Revenue Trend'
                },
                'intent': 'analytics',
                'analysis_result': [{
                    'success': True,
                    'output': 'The monthly revenue shows an upward trend.',
                    'analysis_data': SAMPLE_TREND_RESULT['result'],
                    'chart_config': SAMPLE_CHART_RESULT['result']
                }]
            }
            
            # Make a request to the endpoint
            response = test_client.post(
                "/analyze",
                json={"query": "What is the trend in monthly revenue?"}
            )
            
            # Check that the response is successful
            assert response.status_code == 200
            
            # Check the response structure
            data = response.json()
            assert data['success'] is True
            assert 'chart_config' in data
            assert 'analysis_metadata' in data
            assert 'trace_id' in data
            
            # Verify trace_analysis_run was called with the correct query
            mock_trace.assert_called_once_with("What is the trend in monthly revenue?")
    
    def test_error_handling(self, test_client):
        """Test error handling in the API endpoints"""
        # Test /query endpoint error handling
        with patch('main.trace_agent_run') as mock_trace:
            mock_trace.side_effect = Exception("Test error")
            
            # Make a request to the endpoint
            response = test_client.post(
                "/query",
                json={"query": "What is the trend in monthly revenue?"}
            )
            
            # Check the response
            assert response.status_code == 500
            data = response.json()
            assert 'detail' in data
            
        # Test /analyze endpoint error handling
        with patch('main.trace_analysis_run') as mock_trace:
            mock_trace.side_effect = Exception("Test error")
            
            # Make a request to the endpoint
            response = test_client.post(
                "/analyze",
                json={"query": "What is the trend in monthly revenue?"}
            )
            
            # Check the response
            data = response.json()
            assert data['success'] is False
            assert data['error'] == "Test error"
    
    def test_end_to_end_workflow(self, mock_langgraph):
        """Test end-to-end workflow via the /analyze endpoint using mocked tracing."""
        # Mock trace_analysis_run at the point where main.py imports it
        expected_analysis_result = {
            'final_answer': {
                'type': 'chart',
                'data': SAMPLE_CHART_RESULT['result']['plotly'],
                'title': 'Monthly Revenue Trend',
            },
            'intent': 'analytics',
            'analysis_result': [
                {
                    'success': True,
                    'output': 'The monthly revenue shows an upward trend.',
                    'analysis_data': SAMPLE_TREND_RESULT['result'],
                    'chart_config': SAMPLE_CHART_RESULT['result'],
                }
            ],
        }

        with patch('main.trace_analysis_run', return_value=expected_analysis_result):
            client = TestClient(app)
            response = client.post(
                '/analyze',
                json={'query': 'What is the trend in monthly revenue?'},
            )

        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True
        assert 'chart_config' in data
        assert data['chart_config'] is not None
        assert 'analysis_metadata' in data
        assert 'trace_id' in data