# Supervisor / Orchestrator + AgentRegistry — Implementation TODO

> **Design reference:** [`plans/supervisor_orchestrator_design.md`](plans/supervisor_orchestrator_design.md)  
> **Scope lock:** No improvements beyond Phase 8. New ideas → [`plans/backlog.md`](plans/backlog.md)  
> **Process rule:** Each phase = one sprint branch. Merge via PR before starting the next phase.

---

## Branch Strategy

| Phase | Branch                                | Merges Into               |
| ----- | ------------------------------------- | ------------------------- |
| 1     | `feature/phase-1-base-agent`          | `main` (or feature trunk) |
| 2     | `feature/phase-2-registry`            | `main`                    |
| 3     | `feature/phase-3-supervisor-node`     | `main`                    |
| 4     | `feature/phase-4-unified-state`       | `main`                    |
| 5     | `feature/phase-5-promote-workflow-v2` | `main`                    |
| 6     | `feature/phase-6-compile-once`        | `main`                    |
| 7     | `feature/phase-7-retire-legacy`       | `main`                    |
| 8     | `feature/phase-8-forecast-agent`      | `main`                    |

```bash
# Start each phase
git checkout main && git pull
git checkout -b feature/phase-N-name

# End each phase — merge back with history
git checkout main
git merge --no-ff feature/phase-N-name
```

---

## Phase 1 — BaseAgent Contract

**Branch:** `feature/phase-1-base-agent`  
**Goal:** Introduce `BaseAgent` ABC. Zero behaviour change; existing tests must stay green.

- [ ] **1.1** Create branch: `git checkout -b feature/phase-1-base-agent`
- [ ] **1.2** Create [`backend/agents/base_agent.py`](backend/agents/base_agent.py) with `BaseAgent` ABC:
  - Abstract property `name: str`
  - Concrete property `needs_validation: bool` (default `False`)
  - Abstract method `run(query: str) -> Dict[str, Any]`
  - Docstring specifying required keys: `success`, `output`, `error`
- [ ] **1.3** Run existing test suite — confirm zero failures: `pytest backend/tests/ -v`
- [ ] **1.4** Open PR for Phase 1. Merge after CI passes.

---

## Phase 2 — Registry + Decorators

**Branch:** `feature/phase-2-registry`  
**Goal:** `AgentRegistry` is live; existing agents registered; import test passes.

- [ ] **2.1** Create branch: `git checkout -b feature/phase-2-registry`
- [ ] **2.2** Create [`backend/agents/registry.py`](backend/agents/registry.py):
  - `AgentRegistry` class with `_registry: Dict[str, Type[BaseAgent]]`
  - `_instances: Dict[str, BaseAgent]` (empty until Phase 6 `warm_up()`)
  - `register(key: str)` class method — decorator factory (raises `ValueError` on duplicate key)
  - `get(key: str)` class method — raises `KeyError` for unknown key
  - `warm_up()` class method — instantiates all registered agents (called in Phase 6)
  - `get_instance(key: str)` class method — raises `RuntimeError` if not warmed up
  - `list_keys()` class method
  - Module-level alias: `register_agent = AgentRegistry.register`
- [ ] **2.3** Extend [`backend/agents/sql_agent.py`](backend/agents/sql_agent.py):
  - Add `from agents.base_agent import BaseAgent`
  - Add `from agents.registry import register_agent`
  - Change class signature: `class SQLAgent(BaseAgent):`
  - Add `@register_agent("sql")` decorator on the class
  - Add `name` property returning `"sql"`
  - Add `needs_validation` property returning `True` (SQL path requires validation)
  - Verify existing `run()` method returns `{"success": bool, "output": str, "error": ...}`
- [ ] **2.4** Extend [`backend/agents/analysis_agent.py`](backend/agents/analysis_agent.py):
  - Add `from agents.base_agent import BaseAgent`
  - Add `from agents.registry import register_agent`
  - Change class signature: `class AnalysisAgent(BaseAgent):`
  - Add `@register_agent("analytics")` decorator on the class
  - Add `name` property returning `"analytics"`
  - `needs_validation` inherits default `False` (analytics skips validation)
  - Verify existing `run()` method returns `{"success": bool, "output": str, "error": ...}`
- [ ] **2.5** Update [`backend/agents/__init__.py`](backend/agents/__init__.py):
  - Import `registry` module so that `@register_agent` decorators execute at package load
  - Import `sql_agent` and `analysis_agent` to trigger registration
  ```python
  from . import registry       # must be first
  from . import sql_agent      # triggers @register_agent("sql")
  from . import analysis_agent # triggers @register_agent("analytics")
  ```
- [ ] **2.6** Write smoke test in `backend/tests/test_registry.py`:
  - `from agents import registry` (triggers registrations)
  - Assert `AgentRegistry.list_keys() == ["sql", "analytics"]`
  - Assert `AgentRegistry.get("sql")` returns `SQLAgent`
  - Assert `AgentRegistry.get("unknown")` raises `KeyError`
- [ ] **2.7** Run full test suite: `pytest backend/tests/ -v` — confirm zero failures
- [ ] **2.8** Open PR for Phase 2. Merge after CI passes.

---

## Phase 3 — `supervisor_node` + `workflow_v2`

**Branch:** `feature/phase-3-supervisor-node`  
**Goal:** New node and workflow exist and are integration-tested. Old workflow unchanged.

- [ ] **3.1** Create branch: `git checkout -b feature/phase-3-supervisor-node`
- [ ] **3.2** Create [`backend/graph/nodes/supervisor_node.py`](backend/graph/nodes/supervisor_node.py):
  - Import `AgentRegistry` from `agents.registry`
  - Reads `state["intent"]` to select agent
  - Calls `agent_cls()` then `agent.run(state["query"])`
  - **Risk 1 mitigation:** Add three `assert` statements after `agent.run()`:
    - `assert result` — non-empty
    - `assert "success" in result` — key present
    - `assert "output" in result` — key present
  - On `AssertionError`, log ERROR with `log_with_props` and re-raise
  - Returns state patch: `{"agent_result": [result], "agent_name": intent, "needs_validation": agent.needs_validation}`
- [ ] **3.3** Update [`backend/graph/nodes/__init__.py`](backend/graph/nodes/__init__.py):
  - Add `from .supervisor_node import supervisor_node`
  - Add `"supervisor_node"` to `__all__`
- [ ] **3.4** Create [`backend/graph/workflow_v2.py`](backend/graph/workflow_v2.py):
  - Import `supervisor_node` instead of `sql_node` / `analysis_node`
  - `query_router` → `supervisor` (unconditional edge — router just sets intent)
  - `supervisor` → conditional edge: `"validator"` if `needs_validation` else `"answer"`
  - `validator` → `answer` → `feedback` → conditional (accept/improve/fail)
  - **Risk 2 mitigation:** Call `graph.compile()` without `CallbackHandler()` (no callbacks at compile time)
  - Expose `_COMPILED_GRAPH` as module-level singleton
  - Expose `get_workflow()` function returning `_COMPILED_GRAPH`
  - Add `import agents` before graph build to ensure decorators have run
- [ ] **3.5** Write integration test `backend/tests/test_workflow_v2.py`:
  - Test SQL intent path: mock `SQLAgent.run()`, invoke `workflow_v2`, assert `agent_result` is populated
  - Test analytics intent path: mock `AnalysisAgent.run()`, invoke `workflow_v2`, assert `agent_result` is populated
  - Test unknown intent: assert `KeyError` is raised from `supervisor_node`
- [ ] **3.6** Run full test suite: `pytest backend/tests/ -v` — confirm zero failures
- [ ] **3.7** Open PR for Phase 3. Merge after CI passes.

---

## Phase 4 — Unified `AgentState` _(ATOMIC PR — Risk 1 critical gate)_

**Branch:** `feature/phase-4-unified-state`  
**Goal:** Add new fields to state; `answer_node` updated to read `agent_result` first.

> ⚠️ **ATOMIC RULE:** The `state.py` change and the `answer_node.py` change MUST be in the same PR and same commit. They cannot be split. Merging state changes without `answer_node` changes (or vice versa) will cause silent blank responses.

- [ ] **4.1** Create branch: `git checkout -b feature/phase-4-unified-state`
- [ ] **4.2** Update [`backend/graph/state.py`](backend/graph/state.py) — add three new fields:
  ```python
  agent_result:     Annotated[List[Dict[str, Any]], operator.add]
  agent_name:       str
  needs_validation: bool
  ```
  Keep all existing fields (`sql_result`, `analysis_result`, etc.) intact.
- [ ] **4.3** Update [`backend/graph/nodes/answer_node.py`](backend/graph/nodes/answer_node.py) — **SAME COMMIT as 4.2**:
  - Rewrite the result-selection block at the top of `answer_node()`:
    - **First:** check `state.get("agent_result")` — if present, use it
      - Log INFO: `"answer_node: reading from agent_result"` with `agent_name`
    - **Second:** check `state.get("analysis_result")` — legacy fallback
      - Log WARNING: `"answer_node: falling back to analysis_result — supervisor_node not active"`
    - **Third:** check `state.get("sql_result")` — legacy fallback
      - Log WARNING: `"answer_node: falling back to sql_result — supervisor_node not active"`
    - **Otherwise:** Log ERROR: `"answer_node: NO result field found"` — return error widget
  - The rest of the formatting logic remains unchanged
- [ ] **4.4** Verify atomicity: `git diff HEAD --name-only` must show BOTH `state.py` AND `answer_node.py` in the same diff
- [ ] **4.5** Run full integration test of `workflow_v2` end-to-end:
  - SQL query → assert `state["agent_result"]` populated AND `final_answer` is non-empty string
  - Analytics query → assert `state["agent_result"]` populated AND `final_answer` is non-empty string
- [ ] **4.6** Run full test suite: `pytest backend/tests/ -v` — confirm zero failures
- [ ] **4.7** Open PR for Phase 4. PR description must explicitly state the atomic rule was followed. Merge after CI passes.

---

## Phase 5 — Promote `workflow_v2` to Primary

**Branch:** `feature/phase-5-promote-workflow-v2`  
**Goal:** All production traffic routes through `workflow_v2`. Old workflow disabled.

- [ ] **5.1** Create branch: `git checkout -b feature/phase-5-promote-workflow-v2`
- [ ] **5.2** Update [`backend/observability/tracing.py`](backend/observability/tracing.py):
  - Change import: `from graph.workflow_v2 import get_workflow` (remove `create_workflow` import)
  - In `trace_agent_run()`: replace `graph = create_workflow()` with `graph = get_workflow()`
  - In `trace_analysis_run()`: same swap
- [ ] **5.3** Update [`backend/main.py`](backend/main.py):
  - If `create_workflow` is directly called anywhere in `main.py`, replace with `get_workflow()`
- [ ] **5.4** Mark [`backend/graph/workflow.py`](backend/graph/workflow.py) deprecated:
  - Add comment block at top: `# DEPRECATED: Use workflow_v2.py. This file is kept for Phase 7 removal.`
  - Do NOT delete yet
- [ ] **5.5** Run end-to-end smoke test against the live server:
  - `POST /query` with a retrieval question → confirm valid response
  - `POST /query` with an analytics question → confirm valid response
  - `GET /health` → `{"status": "healthy"}`
- [ ] **5.6** Run full test suite: `pytest backend/tests/ -v` — confirm zero failures
- [ ] **5.7** Open PR for Phase 5. Merge after CI + manual smoke test pass.

---

## Phase 6 — Compile-Once + Caching _(Risk 2 critical gate)_

**Branch:** `feature/phase-6-compile-once`  
**Goal:** `CallbackHandler` moved to invoke time; startup warmup added; Langfuse traces verified.

> ⚠️ **MANDATORY PRE-MERGE GATE:** After deploying Phase 6, manually send one SQL query and one analytics query. Verify BOTH appear in the Langfuse dashboard with correct trace content. Do not merge if traces are missing.

- [ ] **6.1** Create branch: `git checkout -b feature/phase-6-compile-once`
- [ ] **6.2** Update [`backend/graph/workflow_v2.py`](backend/graph/workflow_v2.py) — confirm no `CallbackHandler` at compile time:
  - Verify `_COMPILED_GRAPH = _build_graph().compile()` has NO `with_config({"callbacks": ...})`
  - If present, remove it now
- [ ] **6.3** Update [`backend/observability/tracing.py`](backend/observability/tracing.py):
  - **Risk 2 mitigation:** In both `trace_agent_run()` and `trace_analysis_run()`:
    - Create `langfuse_handler = CallbackHandler()` immediately before `graph.invoke()`
    - Pass as: `graph.invoke(initial_state, config={"callbacks": [langfuse_handler]})`
    - Remove any `with_config()` calls that bake in the handler
- [ ] **6.4** Update [`backend/main.py`](backend/main.py) — add FastAPI startup event:
  ```python
  @app.on_event("startup")
  async def startup_event():
      # Risk 2 mitigation: validate Langfuse auth at startup
      try:
          langfuse.auth_check()
          logger.info("Langfuse auth check passed")
      except Exception as e:
          logger.warning(f"Langfuse auth check failed: {e} — traces may not appear")

      # Phase 6: warm up all registered agents
      from agents.registry import AgentRegistry
      AgentRegistry.warm_up()
      logger.info(f"AgentRegistry warmed up: {AgentRegistry.list_keys()}")
  ```
- [ ] **6.5** Update [`backend/graph/nodes/supervisor_node.py`](backend/graph/nodes/supervisor_node.py) — switch to warmed-up instance:
  - Replace `agent_cls = AgentRegistry.get(intent); agent = agent_cls()`
  - With `agent = AgentRegistry.get_instance(intent)`
- [ ] **6.6** Manual pre-merge verification (document results in PR):
  - Start server: `uvicorn main:app --reload`
  - Send SQL query via `curl` or frontend
  - Open Langfuse dashboard — confirm trace appears with correct span names
  - Send analytics query
  - Confirm second trace appears
  - Screenshot/record trace IDs in PR description
- [ ] **6.7** Run full test suite: `pytest backend/tests/ -v` — confirm zero failures
- [ ] **6.8** Open PR for Phase 6. Do NOT merge without completing 6.6.

---

## Phase 7 — Retire Legacy Components

**Branch:** `feature/phase-7-retire-legacy`  
**Goal:** All legacy node files and old workflow removed. `answer_node` legacy fallbacks removed.

- [ ] **7.1** Create branch: `git checkout -b feature/phase-7-retire-legacy`
- [ ] **7.2** Search for any remaining direct usages of `sql_node` or `analysis_node` in production code:
  ```bash
  grep -r "sql_node\|analysis_node\|from .sql_node\|from .analysis_node" backend/ --include="*.py"
  ```
  Confirm results are only in `sql_node.py` and `analysis_node.py` themselves.
- [ ] **7.3** Delete [`backend/graph/nodes/sql_node.py`](backend/graph/nodes/sql_node.py)
- [ ] **7.4** Delete [`backend/graph/nodes/analysis_node.py`](backend/graph/nodes/analysis_node.py)
- [ ] **7.5** Update [`backend/graph/nodes/__init__.py`](backend/graph/nodes/__init__.py):
  - Remove `from .sql_node import sql_node`
  - Remove `from .analysis_node import analysis_node`
  - Remove `"sql_node"` and `"analysis_node"` from `__all__`
- [ ] **7.6** Update [`backend/graph/nodes/answer_node.py`](backend/graph/nodes/answer_node.py):
  - Remove the legacy `elif state.get("analysis_result")` fallback block
  - Remove the legacy `elif state.get("sql_result")` fallback block
  - Keep only the `agent_result` path + the error-path else block
  - Add comment: `# Legacy sql_result / analysis_result paths retired in Phase 7`
- [ ] **7.7** Delete or archive [`backend/graph/workflow.py`](backend/graph/workflow.py):
  - Option A (preferred): Delete `workflow.py`
  - Option B: Rename to `workflow_legacy.py` with prominent deprecation notice
- [ ] **7.8** Search for any remaining references to `create_workflow` in production code:
  ```bash
  grep -r "create_workflow" backend/ --include="*.py"
  ```
  Confirm zero results outside of archived/deleted files.
- [ ] **7.9** Run full test suite: `pytest backend/tests/ -v` — confirm zero failures
- [ ] **7.10** Run end-to-end smoke test (same as Phase 5 step 5.5)
- [ ] **7.11** Open PR for Phase 7. Merge after CI passes.

---

## Phase 8 — Add New Agent as Proof _(Zero-touch workflow gate)_

**Branch:** `feature/phase-8-forecast-agent`  
**Goal:** `ForecastAgent` added with zero changes to `workflow_v2.py`. This proves the architecture works.

> ⚠️ **PROOF GATE:** If Phase 8 requires any edit to `workflow_v2.py`, `supervisor_node.py`, `state.py`, or `answer_node.py` to make the new agent work, the architecture has failed and must be redesigned. Log the gap and revisit.

- [ ] **8.1** Create branch: `git checkout -b feature/phase-8-forecast-agent`
- [ ] **8.2** Create [`backend/agents/forecast_agent.py`](backend/agents/forecast_agent.py):
  - `from agents.base_agent import BaseAgent`
  - `from agents.registry import register_agent`
  - `@register_agent("forecast")`
  - `class ForecastAgent(BaseAgent):`
  - Implement `name` property returning `"forecast"`
  - Implement minimal `run(query)` returning `{"success": True, "output": "Forecast: [stub result]", "error": None}`
  - `needs_validation` defaults to `False`
- [ ] **8.3** Update [`backend/agents/__init__.py`](backend/agents/__init__.py):
  - Add `from . import forecast_agent` (triggers `@register_agent("forecast")`)
- [ ] **8.4** Update [`backend/graph/nodes/query_router_node.py`](backend/graph/nodes/query_router_node.py):
  - Extend the router prompt to include `"forecast"` as a third category
  - Add `"forecast"` to the validation list (alongside `"sql"` and `"analytics"`)
  - Verify the fallback default remains `"sql"`
- [ ] **8.5** Confirm `workflow_v2.py` has NOT been modified:
  ```bash
  git diff main -- backend/graph/workflow_v2.py
  ```
  Output must be empty (no changes).
- [ ] **8.6** Write integration test for forecast path:
  - Mock `ForecastAgent.run()` returning valid stub
  - Run `workflow_v2` with `intent="forecast"` set in initial state
  - Assert `state["agent_result"]` populated
  - Assert `state["agent_name"] == "forecast"`
  - Assert `final_answer` is non-empty
- [ ] **8.7** Run full test suite: `pytest backend/tests/ -v` — confirm zero failures
- [ ] **8.8** Run end-to-end smoke test with a forecast-type query
- [ ] **8.9** Document in PR: confirm that `workflow_v2.py` was NOT changed (include `git diff` output)
- [ ] **8.10** Open PR for Phase 8. Merge after CI + proof gate confirmed.

---

## Post-Phase 8 — Backlog (NOT in scope for this sprint)

Any improvements discovered during the migration sprint are recorded here and NOT implemented until Phase 8 is merged and verified.

- [ ] **BACKLOG:** Async agent execution via `asyncio`
- [ ] **BACKLOG:** Per-agent timeout configuration in `BaseAgent`
- [ ] **BACKLOG:** Agent-level retry logic with exponential backoff
- [ ] **BACKLOG:** Streaming response support
- [ ] **BACKLOG:** Agent capability metadata in registry (exposed via `/agents` endpoint)
- [ ] **BACKLOG:** `stream_mode` support in `workflow_v2`
- [ ] **BACKLOG:** Thread-safe `AgentRegistry._instances` (if multi-threaded server)

---

## Risk Summary

| Risk                                                 | Phase where mitigated | Key mitigation                                                                                    |
| ---------------------------------------------------- | --------------------- | ------------------------------------------------------------------------------------------------- |
| R1: `answer_node` reads wrong field → blank response | Phase 4               | Atomic PR (state.py + answer_node.py), assertions in supervisor_node, WARNING logs in answer_node |
| R2: Langfuse traces disappear after compile-once     | Phase 6               | CallbackHandler at invoke time, auth_check at startup, mandatory pre-merge manual verification    |

---

## Definition of Done (Full Sprint)

- [ ] All 8 phases merged to main
- [ ] `pytest backend/tests/ -v` shows zero failures
- [ ] End-to-end: SQL, analytics, and forecast queries all return valid responses via API
- [ ] Langfuse dashboard shows traces for all three query types
- [ ] `workflow_v2.py` was NOT modified in Phase 8 (proof gate)
- [ ] `plans/backlog.md` created with any improvements discovered during the sprint
