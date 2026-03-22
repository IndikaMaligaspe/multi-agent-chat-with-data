# PR: `feature/analyzer_agent` → `master`

## Summary

This PR closes the Analysis Agent feature cycle (Phases 0–8). All phases have been merged incrementally via sprint PRs into `feature/analyzer_agent` and are now ready for merge to `master`.

---

## What Was Built

A complete analytics pipeline layered on top of the existing DataChat SQL chat system, enabling natural language statistical analysis, trend detection, outlier identification, forecasting, and chart rendering.

### New Components

| Component           | File                                             | Description                                        |
| ------------------- | ------------------------------------------------ | -------------------------------------------------- |
| Analytics Functions | `backend/analytics/`                             | 7 pure Python functions (no LangChain, no DB)      |
| Analytics Wrapper   | `backend/analytics_mcp_server.py`                | Option B Python class wrapping analytics functions |
| Analysis Agent      | `backend/agents/analysis_agent.py`               | GPT-4o ReAct agent with 7 tools                    |
| Query Router        | `backend/graph/nodes/query_router_node.py`       | LLM-based intent classifier (sql vs analytics)     |
| Analysis Node       | `backend/graph/nodes/analysis_node.py`           | LangGraph node calling AnalysisAgent               |
| Analyze Endpoint    | `backend/main.py`                                | `POST /analyze` dedicated analytics endpoint       |
| Tracing             | `backend/observability/tracing.py`               | `trace_analysis_run()` with Langfuse tagging       |
| Chart Widget        | `frontend/src/components/widgets/ChartWidget.js` | Plotly React renderer with table fallback          |
| Documentation       | `docs/analysis_agent.md`                         | Comprehensive analysis agent documentation         |

### Modified Components

| Component          | File                                                | Change                                                      |
| ------------------ | --------------------------------------------------- | ----------------------------------------------------------- |
| LangGraph Workflow | `backend/graph/workflow.py`                         | New entry point: `query_router_node`; added `analysis_node` |
| AgentState         | `backend/graph/state.py`                            | Added `intent` and `analysis_result` fields                 |
| Answer Node        | `backend/graph/nodes/answer_node.py`                | Handles both SQL and analytics result paths                 |
| Widget Formatter   | `backend/widget_formatter.py`                       | Added `format_as_chart()` method                            |
| Widget Registry    | `frontend/src/components/widgets/WidgetRegistry.js` | Registered `ChartWidget`                                    |
| API Client         | `frontend/src/services/api.js`                      | Added `analyzeQuery()` function                             |
| Consolidated Docs  | `docs/datachat_consolidated_documentation.md`       | Updated all sections for analytics                          |

---

## Architecture

```
POST /query  → query_router_node → intent="sql"       → sql_node → validation → answer
                                 → intent="analytics" → analysis_node          → answer

POST /analyze (new) → analysis_node directly (intent pre-set to "analytics")  → answer
```

The SQL path is **completely unchanged**. The analytics pipeline branches at `query_router_node`.

---

## Analytics Capabilities

| Capability                | Function                    | Tool               |
| ------------------------- | --------------------------- | ------------------ |
| Descriptive statistics    | `compute_descriptive_stats` | `compute_stats`    |
| Pearson correlation       | `compute_correlation`       | `compute_stats`    |
| Time-series trend         | `compute_trend`             | `compute_trend`    |
| Linear forecast           | `compute_forecast`          | `compute_forecast` |
| IQR outlier detection     | `detect_outliers_iqr`       | `detect_outliers`  |
| Z-score outlier detection | `detect_outliers_zscore`    | `detect_outliers`  |
| Plotly chart generation   | `generate_chart_config`     | `generate_chart`   |

Supported chart types: `bar`, `line`, `scatter`, `pie`, `histogram`, `box`

---

## Testing

- ✅ `backend/tests/test_analytics.py` — unit tests for all 7 pure functions
- ✅ `backend/tests/test_analysis_agent.py` — integration tests for AnalysisAgent
- ✅ `backend/tests/test_integration_analysis.py` — end-to-end pipeline tests
- ✅ `backend/tests/test_analysis_edge_cases.py` — edge case coverage

---

## Design Notes

### Option B (Current) — Plain Python Class Wrapper

`analytics_mcp_server.py` is **not** an Anthropic MCP server. It is a plain Python class that wraps the analytics pure functions, identical in pattern to the existing `mcp_server.py`. This is a deliberate architectural choice (Option B) that allows:

1. Zero new dependencies (no `mcp` package)
2. Standard Python debugging
3. In-process performance
4. Clear migration path to Option C

### Future Sprint: `feature/phase-mcp-migration`

When the team is ready to migrate to a proper MCP server (Option C), the migration is a **two-step mechanical change**:

1. Replace `analytics_mcp_server.py` with a proper `@mcp.tool()` decorated server
2. Update `analysis_agent.py` to use `MultiServerMCPClient` instead of direct method calls

The `analytics/` pure functions are **never changed** in this migration. All `# MCP-MIGRATION:` comments in `analytics_mcp_server.py` document the exact future signatures.

---

## PR Checklist

- [x] All sprint PRs (Phases 0–7) merged into `feature/analyzer_agent`
- [x] Analytics pipeline end-to-end tested
- [x] Frontend ChartWidget renders Plotly charts
- [x] Langfuse traces tagged correctly (`query_type: "analysis"`)
- [x] Comprehensive documentation created (`docs/analysis_agent.md`)
- [x] Existing docs updated (`docs/datachat_consolidated_documentation.md`)
- [x] Backwards-compatible: existing SQL path unchanged
- [x] `# MCP-MIGRATION:` comments on all `analytics_mcp_server.py` methods

---

## Reviewers

Please pay particular attention to:

1. **`backend/graph/workflow.py`** — The workflow entry point changed from `sql_node` to `query_router_node`. Verify existing SQL queries still route correctly.
2. **`backend/agents/analysis_agent.py`** — The `data_json` string-passing strategy for analytics tools (see design doc Section 3.7 for rationale).
3. **`backend/analytics_mcp_server.py`** — Confirm the `# MCP-MIGRATION:` comments accurately reflect the future `@mcp.tool()` signatures.

➜ Full technical documentation: [`docs/analysis_agent.md`](./analysis_agent.md)
