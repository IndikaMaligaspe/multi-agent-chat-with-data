"""
ForecastAgent - Agent for time-series forecasting.

This agent is a proof of concept for the zero-touch workflow integration.
It demonstrates that adding a new agent requires only a new file with a
@register_agent decorator, with no changes to workflow_v2.py.
"""

import json
import time
from typing import Dict, Any
from observability.logging import get_logger, log_with_props, RequestContext
from agents.base_agent import BaseAgent
from agents.registry import register_agent

# Initialize logger
logger = get_logger(__name__)

@register_agent("forecast")
class ForecastAgent(BaseAgent):
    """
    Agent for time-series forecasting.
    
    This is a minimal implementation to prove the zero-touch workflow integration.
    In a real implementation, this would use a proper forecasting model.
    """
    
    @property
    def name(self) -> str:
        """Registry key for this agent."""
        return "forecast"
    
    def __init__(self):
        """Initialize the Forecast Agent."""
        logger.debug("Initializing Forecast Agent")
        # In a real implementation, we would initialize models here
    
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
        
        log_with_props(logger, "info", "Executing forecast query with Forecast Agent",
                      query_length=len(query),
                      query_preview=query[:100] + "..." if len(query) > 100 else query,
                      request_id=request_id)
        
        # For this proof of concept, we'll just return a mock forecast
        # In a real implementation, this would use a proper forecasting model
        
        # Mock forecast data
        forecast_data = [
            {"date": "2026-04-01", "value": 120},
            {"date": "2026-05-01", "value": 135},
            {"date": "2026-06-01", "value": 150},
            {"date": "2026-07-01", "value": 142},
            {"date": "2026-08-01", "value": 158},
            {"date": "2026-09-01", "value": 175}
        ]
        
        # Mock chart config
        chart_config = {
            "chart_type": "line",
            "x_axis": "date",
            "y_axis": "value",
            "title": "6-Month Forecast",
            "data": forecast_data
        }
        
        # Generate a human-readable summary
        output = f"""
Forecast for the next 6 months:
- April 2026: 120 units
- May 2026: 135 units
- June 2026: 150 units
- July 2026: 142 units
- August 2026: 158 units
- September 2026: 175 units

The forecast shows an overall upward trend with a 46% increase over the 6-month period.
There is a slight dip in July, but the growth resumes afterward.
        """.strip()
        
        return {
            'success': True,
            'output': output,
            'forecast_data': forecast_data,
            'chart_config': chart_config,
            'error': None
        }