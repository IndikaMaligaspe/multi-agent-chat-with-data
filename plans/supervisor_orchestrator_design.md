# Supervisor / Orchestrator + AgentRegistry — Technical Design

> **Status:** Draft — awaiting approval before implementation begins  
> **Scope lock:** No improvements beyond the 8 phases listed here until Phase 8 is proven green.  
> **Implementation tracking:** [`/TODO.md`](../TODO.md)

---

## 1. Current Architecture (Baseline)

### 1.1 Component Map

```
HTTP Request
    │
    ▼
main.py → trace_agent_run()
              │
              ▼
         create_workflow()          ← rebuilt fresh every request
              │
              ▼
       StateGraph(AgentState)
              │
         ┌────┴─────┐
         │           │
   query_router_node (LLM call)
         │
    ┌────┴─────┐
    │           │
 sql_node   analysis_node
    │           │
    │   (instantiates    (instantiates
    │   SQLAgent()       AnalysisAgent()
    │   fresh each req)  fresh each req)
    │           │
 validation    answer_node ◄──── reads sql_result or analysis_result
    │           │           (hard-coded field-name logic at line ~90–137)
    └───────────┘
         │
    feedback_node → improve_answer_node / error_end_node
```

### 1.2 Identified Structural Deficiencies

| #   | Problem                                                                                                | Impact                                     |
| --- | ------------------------------------------------------------------------------------------------------ | ------------------------------------------ |
| P1  | `workflow.py` must be edited for every new agent                                                       | Fragile, error-prone                       |
| P2  | `AgentState` grows one field per agent (`sql_result`, `analysis_result`, …)                            | State pollution                            |
| P3  | Router is binary (`sql` / `analytics`) — hard-coded in conditional edges                               | Cannot extend                              |
| P4  | Agents instantiated fresh per request — no warmup or reuse                                             | Latency overhead                           |
| P5  | `graph.compile()` AND `CallbackHandler()` both called inside `create_workflow()` — rebuilt per request | Langfuse trace risks on singleton refactor |
| P6  | `answer_node` reads from hard-coded field names with silent `{}` fallback                              | Invisible blank-response bugs              |
| P7  | Node files import from agent modules directly — tightly coupled                                        | Hard to test in isolation                  |

---

## 2. Target Architecture

### 2.1 Design Goals

1. **Zero-touch workflow** — adding a new agent requires only a new file with a `@register_agent` decorator; `workflow.py` never changes.
2. **Single result field** — all agents write to `state["agent_result"]`; `answer_node` reads one field.
3. **Compile-once graph** — LangGraph `compile()` is called once at application startup; `CallbackHandler` is injected at invoke time.
4. **Backward-compatible migration** — each phase keeps the old path alive until the new path is verified.

### 2.2 Target Component Map

```
HTTP Request
    │
    ▼
main.py → trace_agent_run()
              │
              ▼
    _COMPILED_GRAPH  (module-level singleton, compiled once at startup)
              │
         ┌────┴──────────────────┐
         │                       │
   query_router_node         (router sets state["intent"] = registered key)
         │
         ▼
   supervisor_node            ← NEW: single dispatcher node
         │
   AgentRegistry.get("intent")
         │
   agent.run(query) → Dict
   writes → state["agent_result"]
   writes → state["agent_name"]
   writes → state["needs_validation"]
         │
    ┌────┴──────────────────────────────────────┐
    │ needs_validation=True                      │ needs_validation=False
    ▼                                            ▼
 validation_node                           answer_node
    │                                            │
    └────────────────────────────────────────────┘
                        │
                   feedback_node
                 ┌──────┼──────┐
              accept  improve  fail
                 │       │      │
                END  improve  error_end
                     _node     _node
```

---

## 3. New Components

### 3.1 `BaseAgent` — Contract Protocol

**File:** [`backend/agents/base_agent.py`](../backend/agents/base_agent.py)

```python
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
```

**Why ABC not Protocol?** Existing agents are plain classes; ABC enforces the contract at class definition time and produces a clear `TypeError` on missing methods. `Protocol` would be silent until runtime call.

---

### 3.2 `AgentRegistry` — Registration + Decorator

**File:** [`backend/agents/registry.py`](../backend/agents/registry.py)

```python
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
    _instances: Dict[str, BaseAgent] = {}          # populated in Phase 6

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
        for key, cls_ in cls._registry.items():
            cls._instances[key] = cls_()

    @classmethod
    def get_instance(cls, key: str) -> BaseAgent:
        """Returns warmed-up instance (Phase 6+) or raises if warm_up not called."""
        if key not in cls._instances:
            raise RuntimeError(f"Agent '{key}' not warmed up. Call AgentRegistry.warm_up() at startup.")
        return cls._instances[key]

    @classmethod
    def list_keys(cls):
        return list(cls._registry.keys())


# Module-level alias for the decorator
register_agent = AgentRegistry.register
```

---

### 3.3 `supervisor_node` — Single Dispatcher

**File:** [`backend/graph/nodes/supervisor_node.py`](../backend/graph/nodes/supervisor_node.py)

```python
from ..state import AgentState
from agents.registry import AgentRegistry
from observability.logging import get_logger, log_with_props, log_execution_time, RequestContext

logger = get_logger(__name__)

def supervisor_node(state: AgentState) -> AgentState:
    """
    Supervisor / Orchestrator node.

    Reads state["intent"], looks up the registered agent, calls run(),
    and writes the result to state["agent_result"].

    Raises AssertionError if the agent returns an empty or malformed result
    (prevents silent blank-response propagation — Risk 1 mitigation).
    """
    node_name = "supervisor_node"
    request_id = RequestContext.get_request_id()
    intent = state.get("intent", "sql")

    log_with_props(logger, "info", f"Entering {node_name}",
                   node=node_name, request_id=request_id, intent=intent)

    try:
        # Phase 5- safe: use fresh instance; Phase 6+: use get_instance()
        agent_cls = AgentRegistry.get(intent)
        agent = agent_cls()

        with log_execution_time(logger, f"{node_name}_{intent}_execution"):
            result = agent.run(state["query"])

        # --- Risk 1 Mitigation: hard assertion on non-empty output ---
        assert result, (
            f"supervisor_node: agent '{intent}' returned empty result. "
            "This would cause a blank response in answer_node."
        )
        assert "success" in result, f"agent '{intent}' result missing 'success' key"
        assert "output" in result,  f"agent '{intent}' result missing 'output' key"

        needs_validation = agent.needs_validation

        log_with_props(logger, "info", f"Agent '{intent}' completed",
                       node=node_name, request_id=request_id,
                       success=result.get("success"),
                       needs_validation=needs_validation)

        return {
            **state,
            "agent_result": [result],        # list for Annotated[List, operator.add]
            "agent_name": intent,
            "needs_validation": needs_validation,
        }

    except KeyError as e:
        log_with_props(logger, "error", f"Unknown intent '{intent}' in registry",
                       node=node_name, request_id=request_id, error=str(e))
        raise
    except AssertionError as e:
        log_with_props(logger, "error", "supervisor_node assertion failed",
                       node=node_name, request_id=request_id, error=str(e))
        raise
    except Exception as e:
        log_with_props(logger, "error", f"Error in {node_name}",
                       node=node_name, request_id=request_id,
                       error=str(e), exc_info=True)
        raise
```

**Routing after supervisor_node:**

```python
# In workflow_v2.py
graph.add_conditional_edges(
    "supervisor",
    lambda state: "validator" if state.get("needs_validation") else "answer",
    {"validator": "validator", "answer": "answer"},
)
```

---

### 3.4 `workflow_v2` — Compile-Once Graph

**File:** [`backend/graph/workflow_v2.py`](../backend/graph/workflow_v2.py)

```python
"""
workflow_v2.py — Supervisor-based workflow with compile-once pattern.

Key differences from workflow.py:
  - Uses supervisor_node instead of sql_node / analysis_node
  - graph.compile() is called ONCE at module import (not per-request)
  - CallbackHandler is injected at invoke time (not compile time) — Risk 2 mitigation
"""

from langgraph.graph import StateGraph, END
from .state import AgentState
from .nodes import (
    query_router_node, supervisor_node,
    validation_node, answer_node,
    feedback_node, improve_answer_node, error_end_node,
    feedback_router, MAX_FEEDBACK_ATTEMPTS,
)
from observability.logging import get_logger
from agents import registry  # ensure all @register_agent decorators execute

logger = get_logger(__name__)

def _build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("query_router", query_router_node)
    graph.add_node("supervisor",   supervisor_node)
    graph.add_node("validator",    validation_node)
    graph.add_node("answer",       answer_node)
    graph.add_node("feedback",     feedback_node)
    graph.add_node("improve_answer", improve_answer_node)
    graph.add_node("error_end",    error_end_node)

    graph.set_entry_point("query_router")

    # query_router → supervisor (all intents go here; supervisor dispatches internally)
    graph.add_edge("query_router", "supervisor")

    # supervisor → validator OR answer based on needs_validation flag
    graph.add_conditional_edges(
        "supervisor",
        lambda state: "validator" if state.get("needs_validation") else "answer",
        {"validator": "validator", "answer": "answer"},
    )

    graph.add_edge("validator", "answer")
    graph.add_edge("answer",    "feedback")

    graph.add_conditional_edges(
        "feedback",
        feedback_router,
        {"accept": END, "improve": "improve_answer", "fail": "error_end"},
    )

    graph.add_edge("improve_answer", "feedback")
    graph.add_edge("error_end", END)

    return graph


# ── Compile once at module load ──────────────────────────────────────────────
# Risk 2 Mitigation: do NOT attach CallbackHandler() here.
# Pass it at invoke time via config={"callbacks": [CallbackHandler()]}.
_COMPILED_GRAPH = _build_graph().compile()
logger.info("workflow_v2: graph compiled and cached at startup")


def get_workflow():
    """Return the module-level singleton compiled graph."""
    return _COMPILED_GRAPH
```

**Invoke pattern in `tracing.py`** (updated in Phase 6):

```python
from langfuse.langchain import CallbackHandler

# Risk 2 Mitigation: create CallbackHandler at invoke time, not compile time
langfuse_handler = CallbackHandler()
result = graph.invoke(
    initial_state,
    config={"callbacks": [langfuse_handler]},   # per-request, not baked in
)
```

---

### 3.5 Unified `AgentState` — Extended State

**File:** [`backend/graph/state.py`](../backend/graph/state.py) (Phase 4 addition)

```python
class AgentState(TypedDict):
    # ── Existing fields (KEEP — backward compat during transition) ──────────
    query:             str
    intent:            str
    sql_result:        Annotated[List[Dict[str, Any]], operator.add]
    analysis_result:   Annotated[List[Dict[str, Any]], operator.add]
    validation_result: Annotated[List[Dict[str, Any]], operator.add]
    final_answer:      str
    errors:            Annotated[List[Dict[str, Any]], operator.add]
    feedback_score:    int
    feedback_message:  str
    feedback_attempt:  int
    feedback_exceeded: bool

    # ── New fields (added in Phase 4) ───────────────────────────────────────
    agent_result:      Annotated[List[Dict[str, Any]], operator.add]  # unified result
    agent_name:        str          # which agent ran ("sql", "analytics", …)
    needs_validation:  bool         # supervisor sets; conditional edge reads
```

**`answer_node` update rule (Phase 4 — atomic with supervisor_node PR):**

```python
# answer_node reads agent_result FIRST; falls back to legacy fields with explicit logging
def answer_node(state: AgentState) -> AgentState:
    ...
    if state.get("agent_result"):
        # New path: supervisor_node wrote here
        result_obj = state["agent_result"][-1]
        log_with_props(logger, "info", "answer_node: reading from agent_result",
                       agent_name=state.get("agent_name"))
    elif state.get("analysis_result"):
        # Legacy fallback
        log_with_props(logger, "warning",
                       "answer_node: falling back to analysis_result — supervisor_node not yet active")
        result_obj = state["analysis_result"][-1]
    elif state.get("sql_result"):
        # Legacy fallback
        log_with_props(logger, "warning",
                       "answer_node: falling back to sql_result — supervisor_node not yet active")
        result_obj = state["sql_result"][-1] if state["sql_result"] else {}
    else:
        log_with_props(logger, "error",
                       "answer_node: NO result field found — returning error response")
        result_obj = {}
```

---

## 4. File Structure — New and Modified Files

```
backend/
├── agents/
│   ├── __init__.py            [MODIFY] import registry so decorators run at package load
│   ├── base_agent.py          [NEW]    BaseAgent ABC
│   ├── registry.py            [NEW]    AgentRegistry + register_agent decorator
│   ├── sql_agent.py           [MODIFY] extend BaseAgent, add @register_agent("sql"), needs_validation=True
│   └── analysis_agent.py      [MODIFY] extend BaseAgent, add @register_agent("analytics")
│
├── graph/
│   ├── state.py               [MODIFY] add agent_result, agent_name, needs_validation fields
│   ├── workflow.py            [KEEP]   untouched until Phase 5 cutover
│   ├── workflow_v2.py         [NEW]    supervisor-based, compile-once graph
│   │
│   └── nodes/
│       ├── __init__.py        [MODIFY] export supervisor_node in Phase 3
│       ├── supervisor_node.py [NEW]    single dispatcher node
│       ├── answer_node.py     [MODIFY] read agent_result first (Phase 4, atomic)
│       ├── sql_node.py        [KEEP]   retired in Phase 7
│       └── analysis_node.py   [KEEP]   retired in Phase 7
│
├── observability/
│   └── tracing.py             [MODIFY] move CallbackHandler to invoke time (Phase 6)
│
└── main.py                    [MODIFY] Phase 5: swap create_workflow → get_workflow
                                        Phase 6: call AgentRegistry.warm_up() + langfuse.auth_check()
```

---

## 5. Eight-Phase Transition Plan

### Phase 1 — BaseAgent Contract

**Goal:** Introduce `BaseAgent` ABC without breaking anything.  
**Files:** `backend/agents/base_agent.py` (new)  
**Test:** `pytest` on existing tests — nothing should break.

---

### Phase 2 — Registry + Decorators

**Goal:** `AgentRegistry` exists; `SQLAgent` and `AnalysisAgent` are extended from `BaseAgent` and decorated.  
**Files:** `registry.py` (new), `sql_agent.py` (extend + decorate), `analysis_agent.py` (extend + decorate), `agents/__init__.py` (import registry)  
**Test:** Import `AgentRegistry`; verify `AgentRegistry.list_keys() == ["sql", "analytics"]`

---

### Phase 3 — `supervisor_node` + `workflow_v2`

**Goal:** `supervisor_node` exists and dispatches correctly. `workflow_v2` compiles but is not yet primary.  
**Files:** `supervisor_node.py` (new), `workflow_v2.py` (new), `nodes/__init__.py` (export supervisor_node)  
**Test:** Integration test: run `workflow_v2` with a SQL query and analytics query in a test harness.

---

### Phase 4 — Unified `AgentState` _(atomic PR — Risk 1 mitigation)_

**Goal:** Add `agent_result / agent_name / needs_validation` to `AgentState`. Update `answer_node` to read `agent_result` first (with legacy fallbacks + explicit logging).  
**Files:** `state.py` (extend), `answer_node.py` (update read logic)  
**PR rule:** `supervisor_node.py` changes and `answer_node.py` changes MUST be in the same PR. They cannot be split.  
**Test:** Run full workflow_v2; verify `agent_result` is populated and `final_answer` is non-empty.

---

### Phase 5 — Promote `workflow_v2` to Primary

**Goal:** `main.py` and `tracing.py` use `get_workflow()` (from `workflow_v2`) instead of `create_workflow()` (from `workflow.py`). Old workflow is disabled but not deleted.  
**Files:** `main.py`, `tracing.py`  
**Test:** End-to-end API smoke test — all existing tests pass.

---

### Phase 6 — Compile-Once + Caching _(Risk 2 mitigation gate)_

**Goal:** Move `CallbackHandler()` from compile time to invoke time. Call `langfuse.auth_check()` + `AgentRegistry.warm_up()` in `main.py` startup event.  
**Files:** `tracing.py`, `main.py`, `workflow_v2.py`  
**Pre-merge gate:** Manually verify a Langfuse trace appears for a test query after this change.  
**Test:** Observe Langfuse dashboard — trace must show for both SQL and analytics queries.

---

### Phase 7 — Retire Legacy Components

**Goal:** Delete `sql_node.py`, `analysis_node.py`, remove their exports from `nodes/__init__.py`. Remove legacy `sql_result`/`analysis_result` checks from `answer_node` (keep field definitions in state for backward compat — do not remove TypedDict fields).  
**Files:** `nodes/__init__.py`, `answer_node.py`, `workflow.py` (mark deprecated with comment)  
**Test:** All tests green. No references to `sql_node` or `analysis_node` in non-test code.

---

### Phase 8 — New Agent as Proof (Forecast Agent)

**Goal:** Add `ForecastAgent` as a minimal new agent that proves zero-touch workflow integration.  
**Files:** `backend/agents/forecast_agent.py` (new, `@register_agent("forecast")`)  
**Test:** Query that triggers `intent="forecast"` routes to `ForecastAgent` without any changes to `workflow_v2.py`.  
**Process gate:** If this phase requires editing `workflow_v2.py` for any reason, the design has failed and must be revisited.

---

## 6. Risk Mitigations

### Risk 1 — `answer_node` reads from wrong field → blank response with `success=True`

**Root cause:** `answer_node` line ~137 falls back to `{}` when `sql_result` is empty. In Phase 4, `supervisor_node` writes to `agent_result`, but if `answer_node` is not updated atomically, it reads the now-empty `sql_result`, gets `{}`, treats as failed, and the failure propagates silently. Langfuse shows green.

**Mitigations (implemented in Phase 3/4):**

| #    | Mitigation                                                                                   | Location             |
| ---- | -------------------------------------------------------------------------------------------- | -------------------- |
| M1.1 | Gate Phase 4 PR: `supervisor_node` and `answer_node` updates in same atomic commit           | PR policy            |
| M1.2 | Hard assertion in `supervisor_node` — raises if `agent.run()` returns empty or missing keys  | `supervisor_node.py` |
| M1.3 | `answer_node` reads `agent_result` first; logs WARNING (not silent) on every legacy fallback | `answer_node.py`     |
| M1.4 | Integration test asserts `final_answer` is non-empty string after Phase 4                    | test suite           |

---

### Risk 2 — Langfuse traces disappear after compile-once change

**Root cause:** Current [`workflow.py:117-120`](../backend/graph/workflow.py:117) calls `CallbackHandler()` inside `create_workflow()` which is called per-request. When Phase 6 replaces this with a singleton compiled graph, the `CallbackHandler` baked at compile time is bound to the wrong trace context for subsequent requests.

**Mitigations (implemented in Phase 6):**

| #    | Mitigation                                                                                                               | Location                |
| ---- | ------------------------------------------------------------------------------------------------------------------------ | ----------------------- |
| M2.1 | `workflow_v2.py` compiles graph WITHOUT `CallbackHandler`                                                                | `workflow_v2.py`        |
| M2.2 | `tracing.py` creates `CallbackHandler()` fresh at each `graph.invoke()` call and passes as `config={"callbacks": [...]}` | `tracing.py`            |
| M2.3 | `langfuse.auth_check()` called at application startup with warning log on failure                                        | `main.py` startup event |
| M2.4 | Phase 6 PR has mandatory pre-merge gate: human manually verifies Langfuse trace appears                                  | PR checklist            |

---

## 7. Process Rule — Scope Lock

> **No scope additions until Phase 8 is proven.**

Any improvement found during this migration sprint is logged to the backlog file [`plans/backlog.md`](./backlog.md) and NOT implemented.

**Required mitigations** listed in Section 6 are in-scope as risk controls.

**Examples of improvements that go to backlog (NOT in scope):**

- Async agent execution
- Agent-level retry logic
- Per-agent timeout configuration
- Streaming responses
- Agent capability metadata in registry

---

## 8. Architecture Diagrams

### 8.1 Current Workflow (v1)

```mermaid
flowchart TD
    QR[query_router_node] -->|sql| SN[sql_node]
    QR -->|analytics| AN[analysis_node]
    SN --> V[validation_node]
    AN --> A[answer_node]
    V --> A
    A --> FB[feedback_node]
    FB -->|accept| E([END])
    FB -->|improve| IA[improve_answer_node]
    FB -->|fail| EE[error_end_node]
    IA --> FB
    EE --> E
```

### 8.2 Target Workflow (v2)

```mermaid
flowchart TD
    QR[query_router_node] --> SUP[supervisor_node]
    SUP -->|needs_validation=true| V[validation_node]
    SUP -->|needs_validation=false| A[answer_node]
    V --> A
    A --> FB[feedback_node]
    FB -->|accept| E([END])
    FB -->|improve| IA[improve_answer_node]
    FB -->|fail| EE[error_end_node]
    IA --> FB
    EE --> E
```

### 8.3 AgentRegistry Lifecycle

```mermaid
flowchart LR
    subgraph import_time [Import Time]
        D1["@register_agent('sql')\nSQLAgent"] --> R[AgentRegistry._registry]
        D2["@register_agent('analytics')\nAnalysisAgent"] --> R
        D3["@register_agent('forecast')\nForecastAgent"] --> R
    end

    subgraph startup [Startup - Phase 6]
        R --> WU[AgentRegistry.warm_up]
        WU --> I[AgentRegistry._instances]
    end

    subgraph per_request [Per Request]
        SN[supervisor_node] --> GI[AgentRegistry.get_instance]
        GI --> I
        I --> RUN[agent.run]
    end
```

### 8.4 Phase Dependency Chain

```mermaid
flowchart LR
    P1[Phase 1\nBaseAgent] --> P2[Phase 2\nRegistry]
    P2 --> P3[Phase 3\nsupervisor_node + workflow_v2]
    P3 --> P4[Phase 4\nUnified AgentState - ATOMIC]
    P4 --> P5[Phase 5\nPromote workflow_v2]
    P5 --> P6[Phase 6\nCompile-once + Caching]
    P6 --> P7[Phase 7\nRetire legacy]
    P7 --> P8[Phase 8\nNew agent proof]
```
