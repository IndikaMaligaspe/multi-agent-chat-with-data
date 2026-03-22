"""
Tests for the LangGraph workflow with query routing.

These tests verify that:
1. The query router correctly classifies queries as SQL or analytics
2. SQL queries are routed to the SQL agent
3. Analytics queries are routed to the Analysis agent
4. The workflow produces correct results for both types of queries
"""

import pytest
from unittest.mock import patch, MagicMock
import json
from langchain_openai import ChatOpenAI
from langchain_core.messages import AIMessage
from graph.workflow import (
    query_router_node, 
    analysis_node, 
    sql_node, 
    answer_node, 
    create_workflow
)

# Sample test data
SAMPLE_SQL_QUERY = "List all customers from the USA"
SAMPLE_ANALYTICS_QUERY = "What is the trend in monthly revenue?"

# Mock responses
MOCK_SQL_RESULT = {
    'success': True,
    'data': [
        {'id': 1, 'name': 'John Doe', 'country': 'USA'},
        {'id': 2, 'name': 'Jane Smith', 'country': 'USA'}
    ],
    'error': None
}

MOCK_ANALYSIS_RESULT = {
    'success': True,
    'output': 'The monthly revenue shows an upward trend with a 15% increase month-over-month.',
    'analysis_data': {
        'direction': 'up',
        'slope_per_period': 1500,
        'r_squared': 0.92
    },
    'chart_config': {
        'chart_type': 'line',
        'title': 'Monthly Revenue Trend',
        'plotly': {
            'data': [{'x': ['Jan', 'Feb', 'Mar'], 'y': [10000, 11500, 13000], 'type': 'line'}],
            'layout': {'title': 'Monthly Revenue Trend'}
        }
    },
    'full_trace': []
}

@pytest.fixture
def mock_llm_classification():
    """Mock the LLM for query classification"""
    with patch('langchain_openai.ChatOpenAI') as mock_llm:
        # Create a mock instance
        mock_instance = MagicMock()
        
        # Configure the mock to return different classifications based on the query
        def mock_invoke(prompt):
            if SAMPLE_SQL_QUERY in prompt:
                return AIMessage(content="sql")
            elif SAMPLE_ANALYTICS_QUERY in prompt:
                return AIMessage(content="analytics")
            else:
                return AIMessage(content="sql")  # Default to SQL
                
        mock_instance.invoke.side_effect = mock_invoke
        mock_llm.return_value = mock_instance
        
        yield mock_llm

@pytest.fixture
def mock_sql_agent():
    """Mock the SQL agent"""
    with patch('agents.sql_agent.SQLAgent') as mock_agent:
        # Create a mock instance
        mock_instance = MagicMock()
        mock_instance.run.return_value = MOCK_SQL_RESULT
        mock_agent.return_value = mock_instance
        
        yield mock_agent

@pytest.fixture
def mock_analysis_agent():
    """Mock the Analysis agent"""
    with patch('agents.analysis_agent.AnalysisAgent') as mock_agent:
        # Create a mock instance
        mock_instance = MagicMock()
        mock_instance.run.return_value = MOCK_ANALYSIS_RESULT
        mock_agent.return_value = mock_instance
        
        yield mock_agent

class TestWorkflow:
    """Test suite for the workflow with query routing"""
    
    def test_query_router_sql_classification(self, mock_llm_classification):
        """Test that the query router correctly classifies SQL queries"""
        # Create a state with a SQL query
        state = {'query': SAMPLE_SQL_QUERY}
        
        # Run the router
        result_state = query_router_node(state)
        
        # Check that the intent is set to 'sql'
        assert 'intent' in result_state
        assert result_state['intent'] == 'sql'
    
    def test_query_router_analytics_classification(self, mock_llm_classification):
        """Test that the query router correctly classifies analytics queries"""
        # Create a state with an analytics query
        state = {'query': SAMPLE_ANALYTICS_QUERY}
        
        # Run the router
        result_state = query_router_node(state)
        
        # Check that the intent is set to 'analytics'
        assert 'intent' in result_state
        assert result_state['intent'] == 'analytics'
    
    def test_sql_node(self, mock_sql_agent):
        """Test that the SQL node correctly processes SQL queries"""
        # Create a state with a SQL query
        state = {'query': SAMPLE_SQL_QUERY, 'intent': 'sql'}
        
        # Run the SQL node
        result_state = sql_node(state)
        
        # Check that the SQL result is added to the state
        assert 'sql_result' in result_state
        assert len(result_state['sql_result']) == 1
        assert result_state['sql_result'][0] == MOCK_SQL_RESULT
    
    def test_analysis_node(self, mock_analysis_agent):
        """Test that the analysis node correctly processes analytics queries"""
        # Create a state with an analytics query
        state = {'query': SAMPLE_ANALYTICS_QUERY, 'intent': 'analytics'}
        
        # Run the analysis node
        result_state = analysis_node(state)
        
        # Check that the analysis result is added to the state
        assert 'analysis_result' in result_state
        assert len(result_state['analysis_result']) == 1
        assert result_state['analysis_result'][0] == MOCK_ANALYSIS_RESULT
    
    def test_answer_node_sql_path(self, mock_sql_agent):
        """Test that the answer node correctly processes SQL results"""
        # Create a state with SQL results
        state = {
            'query': SAMPLE_SQL_QUERY, 
            'intent': 'sql',
            'sql_result': [MOCK_SQL_RESULT]
        }
        
        # Mock the WidgetFormatter
        with patch('graph.workflow.WidgetFormatter') as mock_formatter:
            mock_formatter.format_response.return_value = {'type': 'table', 'data': MOCK_SQL_RESULT['data']}
            
            # Run the answer node
            result_state = answer_node(state)
            
            # Check that the final answer is set
            assert 'final_answer' in result_state
            assert result_state['final_answer']['type'] == 'table'
    
    def test_answer_node_analytics_path(self, mock_analysis_agent):
        """Test that the answer node correctly processes analytics results"""
        # Create a state with analytics results
        state = {
            'query': SAMPLE_ANALYTICS_QUERY, 
            'intent': 'analytics',
            'analysis_result': [MOCK_ANALYSIS_RESULT]
        }
        
        # Mock the WidgetFormatter
        with patch('graph.workflow.WidgetFormatter') as mock_formatter:
            mock_formatter.format_as_chart.return_value = {
                'type': 'chart', 
                'data': MOCK_ANALYSIS_RESULT['chart_config']['plotly']
            }
            
            # Run the answer node
            result_state = answer_node(state)
            
            # Check that the final answer is set
            assert 'final_answer' in result_state
            assert result_state['final_answer']['type'] == 'chart'
    
    def test_workflow_integration(self, mock_llm_classification, mock_sql_agent, mock_analysis_agent):
        """Test the full workflow integration with both SQL and analytics paths"""
        # Mock the StateGraph and other components
        with patch('graph.workflow.StateGraph') as mock_graph, \
             patch('graph.workflow.CallbackHandler') as mock_handler, \
             patch('graph.workflow.WidgetFormatter'):
            
            # Create mock graph instance
            mock_graph_instance = MagicMock()
            mock_graph.return_value = mock_graph_instance
            
            # Mock the compiled graph
            mock_compiled = MagicMock()
            mock_graph_instance.compile.return_value = mock_compiled
            mock_compiled.with_config.return_value = mock_compiled
            
            # Create the workflow
            workflow = create_workflow()
            
            # Check that the workflow was created correctly
            assert workflow is not None
            
            # Verify that the query_router was set as the entry point
            mock_graph_instance.set_entry_point.assert_called_with('query_router')
            
            # Verify that conditional edges were added for routing
            assert mock_graph_instance.add_conditional_edges.call_count >= 1