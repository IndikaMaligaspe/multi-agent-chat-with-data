"""
Test for the BaseAgent abstract base class.
"""

import sys
import os
import pytest
from typing import Dict, Any

# Add the parent directory to sys.path to allow imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from agents.base_agent import BaseAgent


class TestBaseAgent:
    """Tests for the BaseAgent abstract base class."""

    def test_cannot_instantiate_abstract_class(self):
        """Test that BaseAgent cannot be instantiated directly."""
        with pytest.raises(TypeError):
            BaseAgent()  # Should raise TypeError as it's an abstract class

    def test_concrete_implementation(self):
        """Test that a concrete implementation can be instantiated."""
        
        class ConcreteAgent(BaseAgent):
            @property
            def name(self) -> str:
                return "test_agent"
                
            def run(self, query: str) -> Dict[str, Any]:
                return {
                    "success": True,
                    "output": f"Processed: {query}",
                    "error": None
                }
        
        # Should be able to instantiate the concrete implementation
        agent = ConcreteAgent()
        assert agent.name == "test_agent"
        assert agent.needs_validation is False  # Default value
        
        # Test run method
        result = agent.run("test query")
        assert result["success"] is True
        assert result["output"] == "Processed: test query"
        assert result["error"] is None

    def test_needs_validation_override(self):
        """Test that needs_validation can be overridden."""
        
        class ValidatedAgent(BaseAgent):
            @property
            def name(self) -> str:
                return "validated_agent"
                
            @property
            def needs_validation(self) -> bool:
                return True
                
            def run(self, query: str) -> Dict[str, Any]:
                return {
                    "success": True,
                    "output": f"Validated: {query}",
                    "error": None
                }
        
        agent = ValidatedAgent()
        assert agent.needs_validation is True