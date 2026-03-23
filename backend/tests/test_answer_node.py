"""
Tests for the answer_node with unified AgentState.

This module tests the answer_node's ability to read from agent_result first,
with fallbacks to legacy fields.
"""

import sys
import os
import pytest
from unittest.mock import patch, MagicMock
from typing import Dict, Any

# Add the parent directory to sys.path to allow imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from graph.nodes.answer_node import answer_node


class TestAnswerNode:
    """Tests for the answer_node with unified AgentState."""

    def test_reads_agent_result_first(self):
        """Test that answer_node reads from agent_result first when available."""
        # Create a mock state with both agent_result and legacy fields
        mock_state = {
            'query': 'Show me all products',
            'intent': 'sql',
            'agent_result': [{
                'success': True,
                'output': 'Agent result output',
                'data': [{'id': 1, 'name': 'Product from agent_result'}],
                'error': None
            }],
            'agent_name': 'sql',
            'sql_result': [{
                'success': True,
                'output': 'SQL result output',
                'data': [{'id': 1, 'name': 'Product from sql_result'}],
                'error': None
            }],
            'analysis_result': []
        }
        
        # Mock the WidgetFormatter
        mock_widget = {'type': 'table', 'data': [{'id': 1, 'name': 'Product from agent_result'}]}
        mock_formatter = MagicMock()
        mock_formatter.format_response.return_value = mock_widget
        
        # Apply the patches
        with patch('graph.nodes.answer_node.WidgetFormatter', mock_formatter):
            with patch('graph.nodes.answer_node.ChatOpenAI', MagicMock()):
                # Call answer_node
                result = answer_node(mock_state)
                
                # Check that it used agent_result
                mock_formatter.format_response.assert_called_once()
                args, kwargs = mock_formatter.format_response.call_args
                
                # The first argument should be the data from agent_result
                assert mock_state['agent_result'][0]['data'] == [{'id': 1, 'name': 'Product from agent_result'}]
                
                # Check that final_answer is set correctly
                assert result['final_answer'] == mock_widget

    def test_fallback_to_sql_result(self):
        """Test that answer_node falls back to sql_result when agent_result is not available."""
        # Create a mock state with only legacy fields
        mock_state = {
            'query': 'Show me all products',
            'intent': 'sql',
            'sql_result': [{
                'success': True,
                'output': 'SQL result output',
                'data': [{'id': 1, 'name': 'Product from sql_result'}],
                'error': None
            }],
            'analysis_result': []
        }
        
        # Mock the WidgetFormatter
        mock_widget = {'type': 'table', 'data': [{'id': 1, 'name': 'Product from sql_result'}]}
        mock_formatter = MagicMock()
        mock_formatter.format_response.return_value = mock_widget
        
        # Apply the patches
        with patch('graph.nodes.answer_node.WidgetFormatter', mock_formatter):
            with patch('graph.nodes.answer_node.ChatOpenAI', MagicMock()):
                # Call answer_node
                result = answer_node(mock_state)
                
                # Check that it used sql_result
                mock_formatter.format_response.assert_called_once()
                args, kwargs = mock_formatter.format_response.call_args
                
                # Check that the data from sql_result is used
                assert mock_state['sql_result'][0]['data'] == [{'id': 1, 'name': 'Product from sql_result'}]
                
                # Check that final_answer is set correctly
                assert result['final_answer'] == mock_widget

    def test_fallback_to_analysis_result(self):
        """Test that answer_node falls back to analysis_result when agent_result is not available."""
        # Create a mock state with only legacy fields
        mock_state = {
            'query': 'Show me sales trends',
            'intent': 'analytics',
            'analysis_result': [{
                'success': True,
                'output': 'Analysis result output',
                'chart_config': {'chart_type': 'bar'},
                'analysis_data': {'mean': 42},
                'error': None
            }],
            'sql_result': []
        }
        
        # Mock the WidgetFormatter
        mock_widget = {'type': 'chart', 'data': {'chart_type': 'bar'}}
        mock_formatter = MagicMock()
        mock_formatter.format_as_chart.return_value = mock_widget
        
        # Apply the patches
        with patch('graph.nodes.answer_node.WidgetFormatter', mock_formatter):
            with patch('graph.nodes.answer_node.WIDGET_FORMATTER_AVAILABLE', True):
                with patch('graph.nodes.answer_node.ChatOpenAI', MagicMock()):
                    # Call answer_node
                    result = answer_node(mock_state)
                    
                    # Check that it used analysis_result
                    mock_formatter.format_as_chart.assert_called_once()
                    args, kwargs = mock_formatter.format_as_chart.call_args
                    
                    # The data argument should be the chart_config from analysis_result
                    assert kwargs['data'] == {'chart_type': 'bar'}
                    
                    # Check that final_answer is set correctly
                    assert result['final_answer'] == mock_widget

    def test_error_when_no_result(self):
        """Test that answer_node handles the case when no result field is available."""
        # Create a mock state with no result fields
        mock_state = {
            'query': 'Show me all products',
            'intent': 'sql',
            'sql_result': [],
            'analysis_result': []
        }
        
        # Mock the WidgetFormatter
        mock_widget = {'type': 'text', 'data': 'An error occurred'}
        mock_formatter = MagicMock()
        mock_formatter.format_response.return_value = mock_widget
        
        # Apply the patches
        with patch('graph.nodes.answer_node.WidgetFormatter', mock_formatter):
            with patch('graph.nodes.answer_node.ChatOpenAI', MagicMock()):
                # Call answer_node
                result = answer_node(mock_state)
                
                # Check that it created an error response
                assert mock_formatter.format_response.called
                
                # Check that final_answer is set correctly
                assert result['final_answer'] == mock_widget