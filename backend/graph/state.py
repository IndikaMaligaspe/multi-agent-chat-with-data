"""
State definitions for the LangGraph workflow.

This module contains the TypedDict definitions for the state
that is passed between nodes in the workflow graph.
"""

from typing import TypedDict, Annotated, List, Dict, Any
import operator

class AgentState(TypedDict):
    """
    State shared between all nodes — backwards-compatible extension
    
    This state object is passed between nodes in the workflow graph
    and accumulates results from each processing step.
    """
    # ── Existing fields (KEEP — backward compat during transition) ──────────
    query: str                                                # User's original query
    intent: str                                               # "sql" | "analytics"
    sql_result: Annotated[List[Dict[str, Any]], operator.add] # Results from SQL agent
    analysis_result: Annotated[List[Dict[str, Any]], operator.add]  # Results from Analysis agent
    validation_result: Annotated[List[Dict[str, Any]], operator.add]  # Results from validation
    final_answer: str                                         # Final formatted response
    errors: Annotated[List[Dict[str, Any]], operator.add]     # Errors encountered

    # Feedback evaluation fields
    feedback_score: int          # LLM quality score 1-10 (0 = not yet evaluated)
    feedback_message: str        # Evaluator's critique / reasoning
    feedback_attempt: int        # Number of improvement attempts so far
    feedback_exceeded: bool      # True when max attempts reached without passing
    
    # ── New fields (added in Phase 4) ───────────────────────────────────────
    agent_result: Annotated[List[Dict[str, Any]], operator.add]  # unified result
    agent_name: str          # which agent ran ("sql", "analytics", …)
    needs_validation: bool   # supervisor sets; conditional edge reads