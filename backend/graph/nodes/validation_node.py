"""
Validation Node for the LangGraph workflow.

This module contains the validation_node function that validates
the results from the SQL agent.
"""

import time
from ..state import AgentState
from observability.logging import get_logger, log_with_props, log_execution_time, RequestContext

# Initialize logger
logger = get_logger(__name__)

def validation_node(state: AgentState) -> AgentState:
    """
    Validation Agent Node
    
    This node validates the results from the SQL agent by:
    1. Checking if the SQL query was successful
    2. Adding the validation result to the state
    
    Args:
        state: The current workflow state
        
    Returns:
        Updated state with validation results
    """
    node_name = "validation_node"
    request_id = RequestContext.get_request_id()
    
    # Log node entry
    log_with_props(logger, "info", f"Entering {node_name}",
                  node=node_name,
                  request_id=request_id)
    
    try:
        # Measure execution time
        start_time = time.time()
        
        # Here you would call your validation agent to validate the SQL results
        sql_result = state['agent_result'][-1] if state.get('agent_result') and len(state['agent_result']) > 0 else {}
        
        # Simple validation
        is_valid = sql_result.get('success', False)
        
        validation = {
            'is_valid': is_valid,
            'message': 'Query execution successful' if is_valid else 'Validation failed'
        }
        
        # Log validation result
        log_with_props(logger, "info", f"Validation {'succeeded' if is_valid else 'failed'}",
                      node=node_name,
                      request_id=request_id,
                      is_valid=is_valid,
                      execution_time_ms=round((time.time() - start_time) * 1000, 2))
        
        updated_state = {
            **state,
            'validation_result': [validation],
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