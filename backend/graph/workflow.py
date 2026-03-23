"""
DEPRECATED: Use workflow_v2.py instead. This file is kept for Phase 7 removal.

LangGraph workflow for the DataChat application.

This module defines the workflow graph for processing user queries.
It includes nodes for routing queries to the appropriate agent (SQL or Analysis),
executing the queries, validating the results, and generating the final answer.
"""

from langgraph.graph import StateGraph, END
from typing import Dict, Any
from langfuse.langchain import CallbackHandler
import time
from observability.logging import get_logger, log_with_props, RequestContext

# Import state definition
from .state import AgentState

# Import all nodes
from .nodes import (
    sql_node,
    validation_node,
    answer_node,
    feedback_node,
    improve_answer_node,
    error_end_node,
    feedback_router,
    query_router_node,
    analysis_node,
    MAX_FEEDBACK_ATTEMPTS
)

# Initialize logger
logger = get_logger(__name__)

# Build the graph
def create_workflow():
    """
    DEPRECATED: Use workflow_v2.get_workflow() instead.
    
    Build and return the workflow graph
    
    This function creates the LangGraph workflow with the following components:
    - query_router: Classifies queries as 'sql' or 'analytics'
    - sql_agent: Processes SQL queries
    - analysis_agent: Processes analytics queries
    - validator: Validates SQL results
    - answer: Formats the final answer
    - feedback: Evaluates answer quality
    - improve_answer: Improves low-quality answers
    - error_end: Handles persistent low-quality answers
    
    Returns:
        Compiled LangGraph workflow
    """
    request_id = RequestContext.get_request_id()
    
    logger.warning("Using deprecated create_workflow() - switch to workflow_v2.get_workflow()",
                 extra={"props": {"request_id": request_id}})
    
    logger.info("Creating LangGraph workflow",
               extra={"props": {"request_id": request_id}})
    
    # Create the state graph
    graph = StateGraph(AgentState)
    
    # Add nodes
    graph.add_node('query_router', query_router_node)  # NEW — entry point
    graph.add_node('sql_agent', sql_node)
    graph.add_node('analysis_agent', analysis_node)    # NEW
    graph.add_node('validator', validation_node)
    graph.add_node('answer', answer_node)
    graph.add_node('feedback', feedback_node)
    graph.add_node('improve_answer', improve_answer_node)
    graph.add_node('error_end', error_end_node)
    
    logger.debug("Added nodes to workflow graph",
                extra={"props": {"request_id": request_id,
                                "nodes": "query_router, sql_agent, analysis_agent, validator, answer, feedback, improve_answer, error_end"}})
    
    # Set entry point to query_router instead of sql_agent
    graph.set_entry_point('query_router')
    
    # Add conditional edges from query_router based on intent
    graph.add_conditional_edges(
        'query_router',
        lambda state: state.get('intent', 'sql'),
        {
            'sql': 'sql_agent',
            'analytics': 'analysis_agent',
        }
    )
    
    # SQL branch
    graph.add_edge('sql_agent', 'validator')
    graph.add_edge('validator', 'answer')
    
    # Analytics branch
    graph.add_edge('analysis_agent', 'answer')  # Skip validation for analytics
    
    # Shared tail
    graph.add_edge('answer', 'feedback')
    
    # Add conditional edges from feedback based on the feedback_router function
    graph.add_conditional_edges(
        'feedback',
        feedback_router,
        {
            'accept': END,
            'improve': 'improve_answer',
            'fail': 'error_end'
        }
    )
    
    # Add edge from improve_answer back to feedback to create the improvement loop
    graph.add_edge('improve_answer', 'feedback')
    graph.add_edge('error_end', END)
    
    logger.debug("Added edges to workflow graph",
                extra={"props": {"request_id": request_id}})
    
    # Initialize the handler for Langfuse tracing
    langfuse_handler = CallbackHandler()
    
    # Compile and return the graph
    compiled_graph = graph.compile().with_config({"callbacks": [langfuse_handler]})
    
    logger.info("LangGraph workflow created successfully",
               extra={"props": {"request_id": request_id}})
    
    return compiled_graph
