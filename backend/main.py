from fastapi import FastAPI, HTTPException, Request, Depends
from json_encoder import CustomJsonEncoder
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import time
from typing import Union, Dict, Any, Optional
from contextlib import asynccontextmanager
from guardrails_validators import validate_query
from observability.tracing import trace_agent_run, trace_analysis_run, langfuse
from observability.logging import get_logger, RequestContext, log_with_props, log_execution_time
from middleware.logging_middleware import LoggingMiddleware
from security.auth import get_api_key
from security.sanitizer import sanitize_for_log

# Setup Logging with our centralized configuration
logger = get_logger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for the FastAPI application.
    
    This function is called when the application starts up and shuts down.
    It performs the following tasks on startup:
    1. Validates Langfuse authentication (Risk 2 mitigation)
    2. Warms up the AgentRegistry (Phase 6)
    """
    logger.info("Starting DataChat API")
    
    # Risk 2 mitigation: validate Langfuse auth at startup
    try:
        langfuse.auth_check()
        logger.info("Langfuse auth check passed")
    except Exception as e:
        logger.warning(f"Langfuse auth check failed: {e} — traces may not appear")
    
    # Phase 6: warm up all registered agents
    try:
        from agents.registry import AgentRegistry
        AgentRegistry.warm_up()
        logger.info(f"AgentRegistry warmed up: {AgentRegistry.list_keys()}")
    except Exception as e:
        logger.error(f"Failed to warm up AgentRegistry: {e}", exc_info=True)
    
    yield  # This is where the application runs
    
    # Shutdown logic (if any) would go here
    logger.info("Shutting down DataChat API")

app = FastAPI(title="DataChat Backend API", json_encoder=CustomJsonEncoder, lifespan=lifespan)

# Add middleware (order matters - logging middleware should be first to catch all requests)
app.add_middleware(LoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

# VULN-009: Bounded query length prevents ReDoS and unbounded LLM cost
class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="Natural language query")

class QueryResponse(BaseModel):
    success: bool = Field(..., description="Indicates if the query was processed successfully.")
    answer: Union[str, Dict[str, Any]] = Field(None, description="The answer to the query, which can be a string or a widget object.")
    error: Optional[str] = None
    trace_id: Optional[str] = None

class AnalyzeRequest(BaseModel):
    # VULN-009: Bounded query length prevents ReDoS and unbounded LLM cost
    query: str = Field(..., min_length=1, max_length=2000, description="Natural language analysis query")
    context: Optional[Dict[str, Any]] = None

class AnalyzeResponse(BaseModel):
    success: bool
    answer: Union[str, Dict[str, Any]] = None
    chart_config: Optional[Dict[str, Any]] = None
    analysis_metadata: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    trace_id: Optional[str] = None

# The startup event has been replaced with the lifespan context manager above

@app.get("/")
def read_root():
    logger.debug("Root endpoint accessed")
    return {"message": "Welcome to the DataChat Backend API"}

@app.get("/health")
def health_check():
    logger.debug("Health check endpoint accessed")
    return {"status": "healthy"}

# VULN-003: All data-access endpoints require a valid API key.
# Set DATACHAT_API_KEY env var to enable key enforcement.
# When unset the server runs in dev-mode (warning logged on every call).
@app.post("/query", response_model=QueryResponse)
def handle_query(request: QueryRequest, _key: str = Depends(get_api_key)):
    """ Main endpoint to handle natural language queries """
    query = request.query
    request_id = RequestContext.get_request_id()
    
    # Log the incoming request
    log_with_props(logger, "info", "Received query request",
                  query_length=len(query),
                  query_preview=query[:100] + "..." if len(query) > 100 else query,
                  request_id=request_id)
    
    # Validate the query
    validation_result = validate_query(query)
    if not validation_result['valid']:
        log_with_props(logger, "warning", "Query validation failed",
                      error=validation_result['reason'],
                      request_id=request_id)
        return {
            "success": False,
            "answer": None,
            "error": f"Invalid query: {validation_result['reason']}",
            "trace_id": request_id
        }
    
    try:
        # Measure execution time
        start_time = time.time()
        
        # Process the query through the agent
        with log_execution_time(logger, "query_processing"):
            result = trace_agent_run(query)
        
        # Extract the final answer from the result
        final_answer = result.get('final_answer')
        
        # Log success
        execution_time = time.time() - start_time
        log_with_props(logger, "info", "Query processed successfully",
                      execution_time_ms=round(execution_time * 1000, 2),
                      has_answer=bool(final_answer),
                      request_id=request_id)
        
        # Return the response
        return {
            "success": True,
            "answer": final_answer,
            "error": None,
            "trace_id": request_id
        }
        
    except Exception as e:
        # VULN-005: Log full error internally; return only a generic message
        # to the client so that internal stack traces / schema details are
        # never exposed in API responses.
        log_with_props(logger, "error", "Error processing query",
                      error=str(e),
                      request_id=request_id,
                      exc_info=True)

        return {
            "success": False,
            "answer": None,
            "error": "An internal error occurred while processing your query. Please try again.",
            "trace_id": request_id
        }

@app.post("/analyze", response_model=AnalyzeResponse)
def handle_analysis(request: AnalyzeRequest, _key: str = Depends(get_api_key)):
    """ Endpoint specifically for analytical queries """
    query = request.query
    context = request.context or {}
    request_id = RequestContext.get_request_id()

    # VULN-006: Only allowlisted keys are written to RequestContext.
    # Values are sanitized to prevent log-injection via crafted context dicts.
    _ALLOWED_CONTEXT_KEYS = frozenset({"session_id", "user_id", "conversation_id"})
    for key, value in context.items():
        if key in _ALLOWED_CONTEXT_KEYS:
            RequestContext.add_context(key, sanitize_for_log(str(value)))
    
    # Log the incoming request
    log_with_props(logger, "info", "Received analysis request",
                  query_length=len(query),
                  query_preview=query[:100] + "..." if len(query) > 100 else query,
                  context_keys=list(context.keys()),
                  request_id=request_id)
    
    # Validate the query
    validation_result = validate_query(query)
    if not validation_result['valid']:
        log_with_props(logger, "warning", "Analysis query validation failed",
                      error=validation_result['reason'],
                      request_id=request_id)
        return {
            "success": False,
            "answer": None,
            "error": f"Invalid query: {validation_result['reason']}",
            "trace_id": request_id
        }
    
    try:
        # Measure execution time
        start_time = time.time()
        
        # Process the query through the analysis agent
        with log_execution_time(logger, "analysis_processing"):
            result = trace_analysis_run(query)
        
        # Extract the final answer and any chart config from the result
        final_answer = result.get('final_answer')
        
        # Check if the final answer is a widget with chart_config
        chart_config = None
        analysis_metadata = None
        
        if isinstance(final_answer, dict) and final_answer.get('type') == 'chart':
            chart_config = final_answer.get('data')
            analysis_metadata = final_answer.get('metadata')
        
        # Log success
        execution_time = time.time() - start_time
        log_with_props(logger, "info", "Analysis query processed successfully",
                      execution_time_ms=round(execution_time * 1000, 2),
                      has_answer=bool(final_answer),
                      has_chart=bool(chart_config),
                      request_id=request_id)
        
        # Return the response
        return {
            "success": True,
            "answer": final_answer,
            "chart_config": chart_config,
            "analysis_metadata": analysis_metadata,
            "error": None,
            "trace_id": request_id
        }
        
    except Exception as e:
        # VULN-005: Log full error internally; return only a generic message
        # to the client so that internal details are never exposed.
        log_with_props(logger, "error", "Error processing analysis query",
                      error=str(e),
                      request_id=request_id,
                      exc_info=True)

        return {
            "success": False,
            "answer": "An internal error occurred.",
            "chart_config": None,
            "analysis_metadata": None,
            "error": "An internal error occurred while processing your analysis. Please try again.",
            "trace_id": request_id
        }