# Fix Plan: "List the top 10 customers by total order value"

## Summary

Three root causes prevent this query from returning real data.
This document provides exact, file-level instructions for Code mode to fix them
in order of ascending risk.

> **Architecture note:** The project already owns a thread-safe MySQL connection pool
> in [`backend/mcp_server.py`](../backend/mcp_server.py) (singleton `mcp_server`).
> The correct SQL agent implementation wraps that pool with LangChain `Tool` objects
> and drives them with `create_react_agent` from `langgraph.prebuilt`.
> **No new pip packages are required.**

---

## Root Cause Map

| #   | Severity                     | File                                     | Symptom                                                                                             |
| --- | ---------------------------- | ---------------------------------------- | --------------------------------------------------------------------------------------------------- |
| 1   | Low – crashes on Pydantic v2 | `backend/main.py`                        | `error: str = None` raises `PydanticUserError` in Pydantic v2                                       |
| 2   | Medium – silent wrong key    | `backend/graph/nodes/validation_node.py` | reads `sql_result` but supervisor writes to `agent_result` → always empty dict → `is_valid = False` |
| 3   | High – mock placeholder      | `backend/agents/sql_agent.py`            | `run()` always returns `[{"id": 1, "name": "Test"}]` regardless of query                            |

Fix in the order listed (1 → 2 → 3) because each fix is a prerequisite for
validating the next.

---

## Architecture Flow (after fixes)

```mermaid
graph LR
    A[User Query] --> B[query_router_node]
    B -->|intent=sql| C[supervisor_node]
    C -->|agent_result written| D{needs_validation?}
    D -->|True| E[validation_node reads agent_result]
    D -->|False| F[answer_node]
    E --> F
    F --> G[feedback_node]
    G -->|accept| H[END]
    G -->|improve| I[improve_answer_node]
    G -->|fail| J[error_end_node]
```

---

## Fix 1 – Pydantic v2 Type Annotation (`backend/main.py`)

### Problem

```python
# Line 66-67 in main.py  — BROKEN in Pydantic v2
class QueryResponse(BaseModel):
    error: str = None       # ← PydanticUserError: str cannot have default None
    trace_id: str = None    # ← same issue
```

Pydantic v2 requires `Optional[str]` (or `str | None`) whenever `None` is the default.
`Optional` is already imported on line 6 of `main.py`.

### Fix

In `backend/main.py`, update `QueryResponse` (lines 63–67):

```python
class QueryResponse(BaseModel):
    success: bool = Field(..., description="Indicates if the query was processed successfully.")
    answer: Union[str, Dict[str, Any]] = Field(None, description="The answer to the query, which can be a string or a widget object.")
    error: Optional[str] = None    # ← was: error: str = None
    trace_id: Optional[str] = None # ← was: trace_id: str = None
```

**No other changes needed in this file.**

---

## Fix 2 – State Key Mismatch (`backend/graph/nodes/validation_node.py`)

### Problem

`supervisor_node` writes the agent result to `state["agent_result"]` (list, appended),
but `validation_node` reads from `state["sql_result"]`, which is never populated
by `supervisor_node` in the new multi-agent architecture. This means `sql_result`
is always empty, `is_valid` is always `False`, and the validation always "fails"
silently.

```python
# Line 42 in validation_node.py — BROKEN
sql_result = state['sql_result'][-1] if state.get('sql_result') and len(state['sql_result']) > 0 else {}
```

### Fix

In `backend/graph/nodes/validation_node.py`, replace line 42:

```python
# BEFORE
sql_result = state['sql_result'][-1] if state.get('sql_result') and len(state['sql_result']) > 0 else {}

# AFTER
sql_result = state['agent_result'][-1] if state.get('agent_result') and len(state['agent_result']) > 0 else {}
```

**No other changes needed in this file.**

---

## Fix 3 – Restore Real SQL Agent (`backend/agents/sql_agent.py`)

### Problem

When the multi-agent `AgentRegistry` refactor was merged, **both** `SQLAgent`
and `AnalysisAgent` had their real implementations replaced with mocks.
The current `run()` always returns:

```python
{'success': True, 'output': f"SQL result for: {query}", 'data': [{"id": 1, "name": "Test"}], 'error': None}
```

The original `sql_agent.py` (pre-refactor, master branch) used:

- [`mcp_server`](../backend/mcp_server.py) singleton (MySQL pool, already in prod)
- `create_react_agent` from `langgraph.prebuilt` + `Tool` wrappers

### What the multi-agent refactor added (keep these)

| Addition                             | Where        | Why                                                        |
| ------------------------------------ | ------------ | ---------------------------------------------------------- |
| `@register_agent("sql")` decorator   | top of class | required by `AgentRegistry`                                |
| `class SQLAgent(BaseAgent)`          | class def    | required by registry type contract                         |
| `name` property → `"sql"`            | inside class | required by `BaseAgent` abstract                           |
| `needs_validation` property → `True` | inside class | tells `supervisor_node` to route through `validation_node` |

### What the refactor incorrectly discarded (restore these)

- `__init__` logic: `self.llm`, `self.tools`, `self.agent_executor`
- `_create_tools()` method: logged `Tool` wrappers for `get_schema` and `execute_sql`
- `_create_agent()` method: `create_react_agent(model, tools, prompt=system_message)`
- `run()` method body: the real ReAct invocation and raw-data extraction

### Step 3a – No New Packages Required

All required packages are already in `requirements.txt`:
`langchain-openai`, `langchain-core`, `langgraph-prebuilt`, `mysql-connector-python`.

**Do NOT add `langchain-community` or `sqlalchemy`.**

### Step 3b – Verify Environment Variables

The `mcp_server` pool reads these env vars from `.env` (verify they are set):

| Variable          | Description                     |
| ----------------- | ------------------------------- |
| `MYSQL_HOST`      | MySQL host                      |
| `MYSQL_USER`      | MySQL username                  |
| `MYSQL_PASSWORD`  | MySQL password                  |
| `MYSQL_DATABASE`  | MySQL database name             |
| `MYSQL_POOL_SIZE` | Pool size (optional, default 5) |
| `OPENAI_API_KEY`  | Already required by other nodes |

### Step 3c – Rewrite `backend/agents/sql_agent.py`

Replace the entire contents of `backend/agents/sql_agent.py` with the following.
This restores the original master-branch logic and **wraps it** in the
`BaseAgent`/`AgentRegistry` shell the multi-agent refactor requires.

There is also **one bug fix** vs the original master code: the `except` branch
in `run()` now includes an `'output'` key so the `supervisor_node` assertion
`assert "output" in result` (line 61 of `supervisor_node.py`) does not fire.

```python
"""
SQLAgent - Agent for converting natural language to SQL queries.

This module provides an agent that converts natural language questions
about a database into SQL queries and executes them via the existing
ChatWithDataMCPServer (MySQL connection pool).

Architecture:
  Natural language query
      → create_react_agent (GPT-4o-mini)
          → Tool: get_schema  (inspect tables / columns)
          → Tool: execute_sql (run the generated SELECT)
      → structured result dict compatible with BaseAgent contract
"""

import json
import time
from typing import Dict, Any

from langchain_openai import ChatOpenAI
from langchain_core.tools import Tool
from langgraph.prebuilt import create_react_agent

from observability.logging import (
    get_logger, log_with_props, log_execution_time, RequestContext
)
from agents.base_agent import BaseAgent
from agents.registry import register_agent
from mcp_server import mcp_server  # existing thread-safe MySQL pool singleton

logger = get_logger(__name__)


@register_agent("sql")
class SQLAgent(BaseAgent):
    """
    Agent that converts natural language to SQL and executes it.

    Uses LangGraph's create_react_agent with two Tool wrappers around the
    existing ChatWithDataMCPServer singleton.  The agent is stateless across
    calls; all persistent state lives in MySQL.
    """

    # ── BaseAgent contract ─────────────────────────────────────────────────────

    @property
    def name(self) -> str:
        return "sql"

    @property
    def needs_validation(self) -> bool:
        return True

    # ── Initialisation (called once by AgentRegistry.warm_up()) ───────────────

    def __init__(self):
        logger.debug("Initializing SQL Agent")

        start_time = time.time()
        try:
            model_name = "gpt-4o-mini"
            logger.debug(f"Creating LLM instance with model: {model_name}")
            self.llm = ChatOpenAI(model=model_name, temperature=0)

            self.tools = self._create_tools()
            self.agent_executor = self._create_agent()

            initialization_time = time.time() - start_time
            log_with_props(logger, "info", "SQL Agent initialized successfully",
                          model=model_name,
                          initialization_time_ms=round(initialization_time * 1000, 2),
                          tool_count=len(self.tools))

        except Exception as e:
            log_with_props(logger, "error", "Failed to initialize SQL Agent",
                          error=str(e), exc_info=True)
            raise

    # ── Private helpers ────────────────────────────────────────────────────────

    def _create_tools(self):
        """Create MCP-based tools for the agent with per-call logging."""
        logger.debug("Creating SQL Agent tools")

        def get_schema_with_logging(table):
            request_id = RequestContext.get_request_id()
            log_with_props(logger, "info", "Executing get_schema tool",
                          tool="get_schema", table=table, request_id=request_id)
            try:
                with log_execution_time(logger, "get_schema_execution"):
                    result = mcp_server.get_schema(table)
                log_with_props(logger, "info", "get_schema tool executed successfully",
                              tool="get_schema", table=table,
                              success=result.get('success', False),
                              result_size=len(str(result)) if result else 0,
                              request_id=request_id)
                return json.dumps(result)
            except Exception as e:
                log_with_props(logger, "error", "get_schema tool execution failed",
                              tool="get_schema", table=table,
                              error=str(e), request_id=request_id, exc_info=True)
                raise

        def execute_sql_with_logging(query):
            request_id = RequestContext.get_request_id()
            safe_query = query[:100] + "..." if len(query) > 100 else query
            log_with_props(logger, "info", "Executing SQL query",
                          tool="execute_sql", query_preview=safe_query,
                          query_length=len(query), request_id=request_id)
            try:
                with log_execution_time(logger, "execute_sql_execution"):
                    result = mcp_server.execute_query(query)
                success = result.get('success', False)
                if success:
                    row_count = len(result.get('data', [])) if 'data' in result else 0
                    log_with_props(logger, "info", "SQL query executed successfully",
                                  tool="execute_sql", success=success,
                                  row_count=row_count,
                                  query_type=query.strip().upper().split()[0] if query else "UNKNOWN",
                                  request_id=request_id)
                else:
                    log_with_props(logger, "warning", "SQL query execution failed",
                                  tool="execute_sql", success=success,
                                  error=result.get('error', 'Unknown error'),
                                  request_id=request_id)
                return json.dumps(result)
            except Exception as e:
                log_with_props(logger, "error", "execute_sql tool execution failed with exception",
                              tool="execute_sql", error=str(e),
                              request_id=request_id, exc_info=True)
                raise

        return [
            Tool(
                name="get_schema",
                func=get_schema_with_logging,
                description="""Get database schema information.
                Input: table name (string) or empty string for all tables.
                Returns: JSON with table structure including columns and types."""
            ),
            Tool(
                name="execute_sql",
                func=execute_sql_with_logging,
                description="""Execute a SQL query against the database.
                Input: A valid SQL SELECT query (string).
                Returns: JSON with success status and query results."""
            ),
        ]

    def _create_agent(self):
        """Create the SQL agent using LangGraph's create_react_agent."""
        request_id = RequestContext.get_request_id()
        logger.debug("Creating ReAct agent for SQL execution")

        system_message = """You are a SQL expert assistant. Your job is to help users query a database using natural language.

IMPORTANT RULES:
1. ALWAYS call get_schema first to understand the database structure
2. Generate valid SQL SELECT queries based on the schema
3. Use execute_sql to run the query
4. Return results in a clear, natural language format
5. If you need to JOIN tables, check the schema first to understand relationships
6. Use appropriate WHERE clauses, aggregations (COUNT, SUM, AVG), and GROUP BY when needed

Available tables: customers, orders, order_items, products, categories

Be precise and only query for what the user asks."""

        try:
            with log_execution_time(logger, "create_agent_execution"):
                agent_executor = create_react_agent(
                    model=self.llm,
                    tools=self.tools,
                    prompt=system_message,
                )
            log_with_props(logger, "info", "ReAct agent created successfully",
                          agent_type="create_react_agent",
                          tool_count=len(self.tools),
                          request_id=request_id)
            return agent_executor
        except Exception as e:
            log_with_props(logger, "error", "Failed to create ReAct agent",
                          error=str(e), request_id=request_id, exc_info=True)
            raise

    # ── Public interface ───────────────────────────────────────────────────────

    def run(self, query: str) -> Dict[str, Any]:
        """
        Execute natural language query end-to-end.

        Args:
            query: Natural language question about the database

        Returns:
            Dict satisfying BaseAgent contract:
                - success: bool
                - output:  str   (human-readable answer)
                - data:    list  (raw DB rows, may be None)
                - error:   str | None
        """
        request_id = RequestContext.get_request_id()

        log_with_props(logger, "info", "Executing natural language query with SQL Agent",
                      query_length=len(query),
                      query_preview=query[:100] + "..." if len(query) > 100 else query,
                      request_id=request_id)

        start_time = time.time()
        try:
            with log_execution_time(logger, "sql_agent_execution"):
                result = self.agent_executor.invoke({"messages": [("user", query)]})

            log_with_props(logger, "info", "Agent execution complete",
                          execution_time_ms=round((time.time() - start_time) * 1000, 2),
                          request_id=request_id)

            messages = result.get("messages", [])

            # Last AI message contains the final natural-language answer
            final_answer = None
            for msg in reversed(messages):
                if hasattr(msg, 'content') and msg.type == 'ai':
                    final_answer = msg.content
                    break

            # Last tool message from execute_sql contains the raw DB rows
            raw_db_data = None
            for msg in reversed(messages):
                if getattr(msg, 'type', '') == 'tool':
                    try:
                        tool_content = getattr(msg, 'content', '')
                        parsed_tool = (
                            json.loads(tool_content)
                            if isinstance(tool_content, str)
                            else tool_content
                        )
                        if isinstance(parsed_tool, dict) and 'data' in parsed_tool:
                            raw_db_data = parsed_tool['data']
                            log_with_props(logger, "info",
                                          "Extracted raw DB data from tool result",
                                          request_id=request_id,
                                          row_count=len(raw_db_data)
                                          if isinstance(raw_db_data, list) else 0)
                            break
                    except Exception as e:
                        log_with_props(logger, "debug",
                                      "Failed to extract data from tool result",
                                      request_id=request_id, error=str(e))

            log_with_props(logger, "info", "SQL Agent produced final answer",
                          has_answer=bool(final_answer),
                          answer_length=len(final_answer) if final_answer else 0,
                          message_count=len(messages),
                          request_id=request_id)

            return {
                'success': True,
                'output': final_answer or "No answer generated",
                'data': raw_db_data,
                'error': None,
            }

        except Exception as e:
            execution_time = time.time() - start_time
            log_with_props(logger, "error", "SQL Agent execution failed",
                          error=str(e),
                          execution_time_ms=round(execution_time * 1000, 2),
                          query_preview=query[:100] + "..." if len(query) > 100 else query,
                          request_id=request_id, exc_info=True)

            # NOTE: 'output' key is required by supervisor_node assertion (line 61).
            # The original master code omitted it in the error branch — this is the fix.
            return {
                'success': False,
                'output': f"Query failed: {e}",
                'data': None,
                'error': str(e),
            }
```

### Step 3d – Verify the BaseAgent Contract Is Satisfied

`supervisor_node` makes two assertions after `agent.run()` returns
([`supervisor_node.py` lines 56–61](../backend/graph/nodes/supervisor_node.py:56)):

```python
assert result,                      # non-empty dict
assert "success" in result,         # ✓ both branches have it
assert "output"  in result,         # ✓ both branches now have it (bug fixed above)
```

Both the success and failure return paths include all three keys.

---

## Fix 4 – Update `backend/tests/test_registry.py` to Mock SQLAgent Heavy Dependencies

### Problem

[`test_registry.py`](../backend/tests/test_registry.py) has two tests that
directly instantiate `SQLAgent()` or call `AgentRegistry.warm_up()`. After Fix 3
restores the real `__init__`, those tests will fail in any environment where
`OPENAI_API_KEY` is not set, because `ChatOpenAI()` raises `ValueError` without
a valid key — even though no API call is actually made during construction.

| Test                           | Lines | Why it breaks after Fix 3                                           |
| ------------------------------ | ----- | ------------------------------------------------------------------- |
| `test_get_agent_class`         | 33–51 | Calls `sql_agent_cls()` twice — triggers real `SQLAgent.__init__()` |
| `test_warmup_and_get_instance` | 78–91 | Calls `AgentRegistry.warm_up()` which calls `SQLAgent.__init__()`   |

### Tests that are NOT affected (do not touch)

| Test file                                                           | Status          | Reason                                                                        |
| ------------------------------------------------------------------- | --------------- | ----------------------------------------------------------------------------- |
| [`test_workflow_v2.py`](../backend/tests/test_workflow_v2.py)       | ✅ Safe         | Mocks `AgentRegistry.get` — never instantiates real `SQLAgent`                |
| [`test_answer_node.py`](../backend/tests/test_answer_node.py)       | ✅ Safe         | Directly mocks state with `agent_result`                                      |
| [`test_base_agent.py`](../backend/tests/test_base_agent.py)         | ✅ Safe         | Uses inline concrete classes only                                             |
| [`test_forecast_agent.py`](../backend/tests/test_forecast_agent.py) | ✅ Safe         | Only instantiates `ForecastAgent` (no heavy deps)                             |
| [`test_workflow.py`](../backend/tests/test_workflow.py)             | ⛔ Pre-existing | Already broken before our changes (imports deleted `sql_node`) — do not touch |

### Fix

Add `from unittest.mock import patch, MagicMock` to the imports at the top of
[`backend/tests/test_registry.py`](../backend/tests/test_registry.py) and apply
`@patch` decorators to the two affected test methods.

#### Updated `test_get_agent_class`

```python
@patch('agents.sql_agent.create_react_agent', return_value=MagicMock())
@patch('agents.sql_agent.ChatOpenAI', return_value=MagicMock())
def test_get_agent_class(self, mock_llm, mock_react):
    """Test that we can get agent classes from the registry."""
    # Get the SQL agent class
    sql_agent_cls = AgentRegistry.get("sql")
    # Verify it's a BaseAgent subclass
    assert issubclass(sql_agent_cls, BaseAgent), "SQL agent is not a BaseAgent subclass"
    # Verify it has the expected name
    assert sql_agent_cls().name == "sql", "SQL agent name mismatch"
    # Verify it needs validation
    assert sql_agent_cls().needs_validation is True, "SQL agent should need validation"

    # Get the analytics agent class
    analytics_agent_cls = AgentRegistry.get("analytics")
    assert issubclass(analytics_agent_cls, BaseAgent), "Analytics agent is not a BaseAgent subclass"
    assert analytics_agent_cls().name == "analytics", "Analytics agent name mismatch"
    assert analytics_agent_cls().needs_validation is False, "Analytics agent should not need validation"
```

#### Updated `test_warmup_and_get_instance`

```python
@patch('agents.sql_agent.create_react_agent', return_value=MagicMock())
@patch('agents.sql_agent.ChatOpenAI', return_value=MagicMock())
def test_warmup_and_get_instance(self, mock_llm, mock_react):
    """Test warm_up and get_instance."""
    # First, warm up the registry
    AgentRegistry.warm_up()

    # Now we should be able to get instances
    sql_agent = AgentRegistry.get_instance("sql")
    assert sql_agent.name == "sql", "SQL agent name mismatch"

    analytics_agent = AgentRegistry.get_instance("analytics")
    assert analytics_agent.name == "analytics", "Analytics agent name mismatch"

    # The instances should be cached
    assert AgentRegistry.get_instance("sql") is sql_agent, "SQL agent instance not cached"
    assert AgentRegistry.get_instance("analytics") is analytics_agent, "Analytics agent instance not cached"
```

> **Note on `@patch` argument order:** decorators are applied bottom-up, so the
> first argument after `self` receives the patch for the bottom-most decorator
> (`ChatOpenAI` → `mock_llm`), and the second receives `create_react_agent` → `mock_react`.

---

## Validation Checklist (for Code mode)

After applying all **four** fixes, verify with these checks:

- [ ] **Unit test Fix 1**: `from main import QueryResponse; QueryResponse(success=True, answer="ok")` — must not raise `PydanticUserError`
- [ ] **Unit test Fix 2**: Manually invoke `validation_node` with a state containing `agent_result=[{"success": True, "output": "test"}]` and `sql_result=[]` — `is_valid` must be `True`
- [ ] **Unit test Fix 4**: `cd backend && python -m pytest tests/test_registry.py -v` — all registry tests must pass without a real OpenAI key
- [ ] **Integration test Fix 3**: Start the API, POST `{"query": "List the top 10 customers by total order value"}` to `/query` — response must contain real customer rows from the MySQL database (not `[{"id": 1, "name": "Test"}]`)
- [ ] **Run full test suite**: `cd backend && python -m pytest tests/ -v --ignore=tests/test_workflow.py` — all tests must pass (excluding the pre-existing broken `test_workflow.py`)

---

## Files Changed Summary

| File                                     | Change Type            | Lines Affected                                                         |
| ---------------------------------------- | ---------------------- | ---------------------------------------------------------------------- |
| `backend/main.py`                        | Edit                   | Lines 66–67: `str = None` → `Optional[str] = None`                     |
| `backend/graph/nodes/validation_node.py` | Edit                   | Line 42: `sql_result` → `agent_result`                                 |
| `backend/agents/sql_agent.py`            | Full restore + bug fix | Entire file — real `__init__`, `_create_tools`, `_create_agent`, `run` |
| `backend/tests/test_registry.py`         | Edit                   | Add `@patch` to 2 tests; add `MagicMock` import                        |
| `requirements.txt`                       | **No change**          | All needed packages already present                                    |
| `.env`                                   | Verify only            | Ensure `MYSQL_*` vars exist (already required by system)               |

---

## Dependency Notes

- **No new pip installs required.** `langgraph-prebuilt`, `langchain-core`, `langchain-openai`, and `mysql-connector-python` are all already present in `requirements.txt`.
- The MySQL server must be running and seeded with `scripts/init_code.sql` + `scripts/data_loader.sql` before starting the server.
- The `mcp_server` singleton initialises its connection pool at **import time** ([`mcp_server.py` line 317](../backend/mcp_server.py:317)), so MySQL must be reachable when `uvicorn` starts.
- `OPENAI_API_KEY` must be set in `.env` (already required by `query_router_node` and `answer_node`).
- The MySQL pool uses `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` (and optionally `MYSQL_POOL_SIZE`) — verify all are present in `.env`.
