"""
Test for the AgentRegistry.

This module tests the AgentRegistry functionality, including registration,
retrieval, and error handling.
"""

import sys
import os
import pytest
from typing import Dict, Any
from unittest.mock import patch, MagicMock

# Add the parent directory to sys.path to allow imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from agents.registry import AgentRegistry, register_agent
from agents.base_agent import BaseAgent
from agents import registry  # This triggers the registration of all agents


class TestAgentRegistry:
    """Tests for the AgentRegistry."""

    def test_registry_contains_expected_agents(self):
        """Test that the registry contains the expected agents."""
        # The registry should contain both the SQL and analytics agents
        keys = AgentRegistry.list_keys()
        assert "sql" in keys, "SQL agent not registered"
        assert "analytics" in keys, "Analytics agent not registered"
        assert "forecast" in keys, "Forecast agent not registered"
        assert len(keys) == 3, f"Expected 3 agents, got {len(keys)}: {keys}"

    @patch('agents.sql_agent.create_react_agent', return_value=MagicMock())
    @patch('agents.sql_agent.ChatOpenAI', return_value=MagicMock())
    def test_get_agent_class(self, mock_llm, mock_react):
        """Test that we can get agent classes from the registry."""
        # Get the SQL agent class
        sql_agent_cls = AgentRegistry.get("sql")
        # Verify it's a BaseAgent subclass
        assert issubclass(sql_agent_cls, BaseAgent), "SQL agent is not a BaseAgent subclass"
        # Verify it has the expected name
        assert sql_agent_cls().name == "sql", "SQL agent name mismatch"
        # Verify it needs validation
        assert sql_agent_cls().needs_validation is True, "SQL agent should need validation"

        # Get the analytics agent class
        analytics_agent_cls = AgentRegistry.get("analytics")
        # Verify it's a BaseAgent subclass
        assert issubclass(analytics_agent_cls, BaseAgent), "Analytics agent is not a BaseAgent subclass"
        # Verify it has the expected name
        assert analytics_agent_cls().name == "analytics", "Analytics agent name mismatch"
        # Verify it doesn't need validation
        assert analytics_agent_cls().needs_validation is False, "Analytics agent should not need validation"

    def test_get_nonexistent_agent(self):
        """Test that getting a nonexistent agent raises KeyError."""
        with pytest.raises(KeyError):
            AgentRegistry.get("nonexistent")

    def test_duplicate_registration_raises_error(self):
        """Test that registering the same key twice raises ValueError."""
        
        # Try to register a new agent with an existing key
        with pytest.raises(ValueError):
            @register_agent("sql")  # This should raise ValueError
            class DuplicateAgent(BaseAgent):
                @property
                def name(self) -> str:
                    return "sql"
                
                def run(self, query: str) -> Dict[str, Any]:
                    return {"success": True, "output": "test", "error": None}

    def test_get_instance_before_warmup(self):
        """Test that get_instance raises RuntimeError before warm_up is called."""
        # This should raise RuntimeError because warm_up hasn't been called yet
        with pytest.raises(RuntimeError):
            AgentRegistry.get_instance("sql")

    @patch('agents.sql_agent.create_react_agent', return_value=MagicMock())
    @patch('agents.sql_agent.ChatOpenAI', return_value=MagicMock())
    def test_warmup_and_get_instance(self, mock_llm, mock_react):
        """Test warm_up and get_instance."""
        # First, warm up the registry
        AgentRegistry.warm_up()
        
        # Now we should be able to get instances
        sql_agent = AgentRegistry.get_instance("sql")
        assert sql_agent.name == "sql", "SQL agent name mismatch"
        
        analytics_agent = AgentRegistry.get_instance("analytics")
        assert analytics_agent.name == "analytics", "Analytics agent name mismatch"
        
        # The instances should be cached
        assert AgentRegistry.get_instance("sql") is sql_agent, "SQL agent instance not cached"
        assert AgentRegistry.get_instance("analytics") is analytics_agent, "Analytics agent instance not cached"