"""
Agents package for DataChat.

This package contains all agent implementations and the agent registry.
The registry is imported first to ensure it's available when agent modules are imported.
"""

from . import registry       # must be first
from . import sql_agent      # triggers @register_agent("sql")
from . import analysis_agent # triggers @register_agent("analytics")
from . import forecast_agent # triggers @register_agent("forecast")