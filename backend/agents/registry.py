"""
AgentRegistry - Singleton registry for agent classes.

This module provides a registry for agent classes, allowing them to be
registered with a key and retrieved by that key. It also provides a
decorator for registering agent classes.
"""

from typing import Dict, Type
from agents.base_agent import BaseAgent


class AgentRegistry:
    """
    Singleton registry mapping intent-key → BaseAgent subclass.
    
    Usage (in each agent file):
        @register_agent("sql")
        class SQLAgent(BaseAgent): ...
    
    Usage (in supervisor_node):
        agent_cls = AgentRegistry.get("sql")
        agent = agent_cls()
        result = agent.run(query)
    """
    _registry: Dict[str, Type[BaseAgent]] = {}
    _instances: Dict[str, BaseAgent] = {}  # populated in Phase 6

    @classmethod
    def register(cls, key: str):
        """Decorator factory. Key must match values emitted by query_router_node."""
        def decorator(agent_cls: Type[BaseAgent]):
            if key in cls._registry:
                raise ValueError(f"Agent key '{key}' already registered by {cls._registry[key].__name__}")
            cls._registry[key] = agent_cls
            return agent_cls
        return decorator

    @classmethod
    def get(cls, key: str) -> Type[BaseAgent]:
        """Get the agent class for the given key."""
        if key not in cls._registry:
            raise KeyError(f"No agent registered for intent '{key}'. "
                           f"Registered keys: {list(cls._registry.keys())}")
        return cls._registry[key]

    @classmethod
    def warm_up(cls) -> None:
        """
        Phase 6: instantiate every registered agent once at startup.
        After this, get_instance() returns the cached object.
        """
        for key, agent_cls in cls._registry.items():
            cls._instances[key] = agent_cls()

    @classmethod
    def get_instance(cls, key: str) -> BaseAgent:
        """Returns warmed-up instance (Phase 6+) or raises if warm_up not called."""
        if key not in cls._instances:
            raise RuntimeError(f"Agent '{key}' not warmed up. Call AgentRegistry.warm_up() at startup.")
        return cls._instances[key]

    @classmethod
    def list_keys(cls):
        """Return a list of all registered agent keys."""
        return list(cls._registry.keys())


# Module-level alias for the decorator
register_agent = AgentRegistry.register