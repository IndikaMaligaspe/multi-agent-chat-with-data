"""
SQLAgent - Agent for converting natural language to SQL queries.

This module provides an agent that converts natural language questions
about a database into SQL queries and executes them.
"""

import json
import time
from typing import Dict, Any
from observability.logging import get_logger, log_with_props, RequestContext
from agents.base_agent import BaseAgent
from agents.registry import register_agent

# Initialize logger
logger = get_logger(__name__)

@register_agent("sql")
class SQLAgent(BaseAgent):
    """
    Agent that converts natural language to SQL.
    """
    
    @property
    def name(self) -> str:
        """Registry key for this agent."""
        return "sql"
        
    @property
    def needs_validation(self) -> bool:
        """SQL queries require validation."""
        return True
    
    def __init__(self):
        """Initialize the SQL Agent."""
        logger.debug("Initializing SQL Agent")
        # In a real implementation, we would initialize the LLM and tools here
        # For testing purposes, we're keeping this simple
    
    def run(self, query: str) -> Dict[str, Any]:
        """
        Execute the agent logic.
        
        Args:
            query: The user's natural language query
            
        Returns:
            Dict containing at minimum:
                - success: bool
                - output: str (human-readable result)
                - error: str | None (set when success=False)
        """
        request_id = RequestContext.get_request_id()
        
        log_with_props(logger, "info", "Executing natural language query with SQL Agent",
                      query_length=len(query),
                      query_preview=query[:100] + "..." if len(query) > 100 else query,
                      request_id=request_id)
        
        # For testing purposes, we'll just return a mock result
        return {
            'success': True,
            'output': f"SQL result for: {query}",
            'data': [{"id": 1, "name": "Test"}],  # Mock data
            'error': None
        }