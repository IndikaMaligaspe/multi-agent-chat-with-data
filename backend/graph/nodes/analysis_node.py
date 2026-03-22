"""
Analysis Node for the LangGraph workflow.

This module contains the analysis_node function that processes analytics queries
using the AnalysisAgent.
"""

import time
from ..state import AgentState
from observability.logging import get_logger, log_with_props, log_execution_time, RequestContext

# Initialize logger
logger = get_logger(__name__)

def analysis_node(state: AgentState) -> AgentState:
    """
    Analysis Agent Node — mirrors sql_node structure
    
    This node processes analytics queries by:
    1. Calling the AnalysisAgent to execute the query
    2. Adding the result to the state
    
    Args:
        state: The current workflow state
        
    Returns:
        Updated state with analysis results
    """
    node_name = "analysis_node"
    request_id = RequestContext.get_request_id()
    
    # Log node entry with query info
    log_with_props(logger, "info", f"Entering {node_name}",
                  node=node_name,
                  request_id=request_id,
                  query_length=len(state['query']) if 'query' in state else 0)
    
    try:
        # Measure execution time
        with log_execution_time(logger, f"{node_name}_execution"):
            # Import AnalysisAgent inside the function (lazy-import pattern)
            from agents.analysis_agent import AnalysisAgent
            
            agent = AnalysisAgent()
            result = agent.run(state['query'])
        
        # Log successful execution
        success = result.get('success', False)
        log_with_props(logger, "info" if success else "warning",
                      f"Analysis agent execution {'succeeded' if success else 'failed'}",
                      node=node_name,
                      request_id=request_id,
                      success=success,
                      error=result.get('error') if not success else None)
        
        updated_state = {
            **state,
            'analysis_result': state.get('analysis_result', []) + [result],
        }
        
        # Log node exit
        log_with_props(logger, "info", f"Exiting {node_name}",
                      node=node_name,
                      request_id=request_id)
        return updated_state
    except Exception as e:
        # Log any exceptions
        log_with_props(logger, "error", f"Error in {node_name}",
                      node=node_name,
                      request_id=request_id,
                      error=str(e),
                      exc_info=True)
        # Re-raise to maintain normal flow
        raise