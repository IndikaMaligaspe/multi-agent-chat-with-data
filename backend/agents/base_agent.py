"""
BaseAgent - Abstract Base Class for all agents in the DataChat system.

This module defines the contract that all agent implementations must satisfy.
Agents are instantiated once at registry warm-up (Phase 6) and must be
stateless across calls to their run() method.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any


class BaseAgent(ABC):
    """
    Minimal contract every registered agent must satisfy.
    
    Agents are instantiated ONCE at registry warm-up (Phase 6).
    The .run() method must be stateless across calls.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Registry key, e.g. 'sql' or 'analytics'"""
        ...

    @property
    def needs_validation(self) -> bool:
        """
        Whether supervisor_node should route through validation_node.
        Default: False. Override in subclasses where SQL validation is needed.
        """
        return False

    @abstractmethod
    def run(self, query: str) -> Dict[str, Any]:
        """
        Execute the agent logic.
        
        Args:
            query: The user's natural language query
            
        Returns a Dict that MUST contain at minimum:
            {
                "success": bool,
                "output":  str,          # human-readable result
                "error":   str | None,   # set when success=False
            }
        Additional keys (e.g. chart_config, analysis_data) are allowed.
        supervisor_node asserts success/output keys are present.
        """
        ...