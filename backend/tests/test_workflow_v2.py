"""
Integration tests for workflow_v2.

This module tests the workflow_v2 module, which uses the supervisor_node
to dispatch queries to the appropriate agent based on intent.
"""

import sys
import os
import pytest
from unittest.mock import patch, MagicMock
from typing import Dict, Any

# Add the parent directory to sys.path to allow imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from graph.workflow_v2 import _build_graph
from agents.registry import AgentRegistry
from agents.base_agent import BaseAgent


class TestWorkflowV2:
    """Integration tests for workflow_v2."""

    def test_supervisor_node_sql_path(self):
        """Test that supervisor_node correctly handles SQL intent."""
        # Create a mock SQL result
        mock_sql_result = {
            'success': True,
            'output': 'Mock SQL result',
            'data': [{'id': 1, 'name': 'Test'}],
            'error': None
        }
        
        # Create a mock initial state
        initial_state = {
            'query': 'Show me all products',
            'intent': 'sql'
        }
        
        # Create a mock agent
        mock_agent = MagicMock()
        mock_agent.name = 'sql'
        mock_agent.needs_validation = True
        mock_agent.run.return_value = mock_sql_result
        
        # Create a mock agent class
        mock_agent_cls = MagicMock(return_value=mock_agent)
        
        # Patch get_instance (the method supervisor_node calls first) so the
        # warmed-up real agent is not used during this unit test.
        with patch('agents.registry.AgentRegistry.get_instance', return_value=mock_agent):
            # Import supervisor_node here to use the patched AgentRegistry
            from graph.nodes.supervisor_node import supervisor_node

            # Call supervisor_node directly
            result = supervisor_node(initial_state)
            
            # Check that the agent_result contains our mock result
            assert 'agent_result' in result
            assert len(result['agent_result']) == 1
            # Check individual fields instead of the entire object
            assert result['agent_result'][0]['success'] == mock_sql_result['success']
            assert 'output' in result['agent_result'][0]
            assert 'data' in result['agent_result'][0]
            assert result['agent_result'][0]['data'] == mock_sql_result['data']
            assert result['agent_result'][0]['error'] == mock_sql_result['error']
            
            # Check that agent_name is set correctly
            assert result['agent_name'] == 'sql'
            
            # Check that needs_validation is set correctly
            assert result['needs_validation'] is True

    def test_supervisor_node_analytics_path(self):
        """Test that supervisor_node correctly handles analytics intent."""
        # Create a mock analytics result
        mock_chart_config = {
            'chart_type': 'bar',
            'x_axis': 'category',
            'y_axis': 'value',
            'title': 'Sample Chart'
        }
        
        mock_analytics_result = {
            'success': True,
            'output': 'Mock analytics result',
            'analysis_data': {'mean': 42, 'median': 40, 'std_dev': 5},
            'chart_config': mock_chart_config,
            'error': None
        }
        
        # Create a mock initial state
        initial_state = {
            'query': 'Show me sales trends over time',
            'intent': 'analytics'
        }
        
        # Create a mock agent
        mock_agent = MagicMock()
        mock_agent.name = 'analytics'
        mock_agent.needs_validation = False
        mock_agent.run.return_value = mock_analytics_result
        
        # Create a mock agent class
        mock_agent_cls = MagicMock(return_value=mock_agent)
        
        # Patch get_instance (the method supervisor_node calls first) so the
        # warmed-up real agent is not used during this unit test.
        with patch('agents.registry.AgentRegistry.get_instance', return_value=mock_agent):
            # Import supervisor_node here to use the patched AgentRegistry
            from graph.nodes.supervisor_node import supervisor_node

            # Call supervisor_node directly
            result = supervisor_node(initial_state)
            
            # Check that the agent_result contains our mock result
            assert 'agent_result' in result
            assert len(result['agent_result']) == 1
            # Check individual fields instead of the entire object
            assert result['agent_result'][0]['success'] == mock_analytics_result['success']
            assert 'output' in result['agent_result'][0]
            assert 'analysis_data' in result['agent_result'][0]
            assert 'chart_config' in result['agent_result'][0]
            assert result['agent_result'][0]['analysis_data'] == mock_analytics_result['analysis_data']
            assert result['agent_result'][0]['error'] == mock_analytics_result['error']
            
            # Check that agent_name is set correctly
            assert result['agent_name'] == 'analytics'
            
            # Check that needs_validation is set correctly
            assert result['needs_validation'] is False

    def test_supervisor_node_unknown_intent(self):
        """Test that supervisor_node raises KeyError for unknown intent."""
        # Create a mock initial state with unknown intent
        initial_state = {
            'query': 'This is a test',
            'intent': 'unknown'
        }
        
        # Mock the AgentRegistry.get method to raise KeyError
        with patch('agents.registry.AgentRegistry.get', side_effect=KeyError('No agent registered for intent unknown')):
            # Import supervisor_node here to use the patched AgentRegistry
            from graph.nodes.supervisor_node import supervisor_node
            
            # Call supervisor_node should raise KeyError
            with pytest.raises(KeyError):
                supervisor_node(initial_state)