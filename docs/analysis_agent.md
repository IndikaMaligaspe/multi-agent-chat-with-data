# Analysis Agent — Comprehensive Documentation

> **Status:** Implemented · March 2026  
> **Pattern:** Option B (Python class wrapper) — structured for migration to Option C (true MCP protocol)  
> **Base branch:** `feature/analyzer_agent` (merged to `master`)

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Using the Analysis Agent via the API](#2-using-the-analysis-agent-via-the-api)
3. [Available Analytics Functions](#3-available-analytics-functions)
4. [Chart Configuration Options](#4-chart-configuration-options)
5. [Integration with the Existing System](#5-integration-with-the-existing-system)
6. [Future Migration Path to MCP (Option C)](#6-future-migration-path-to-mcp-option-c)
7. [Database Schema Reference](#7-database-schema-reference)
8. [File Reference](#8-file-reference)

---

## 1. Architecture Overview

The Analysis Agent is a second ReAct agent that lives alongside the existing [`SQLAgent`](../backend/agents/sql_agent.py). A new `query_router` node at the front of the LangGraph workflow classifies each incoming user query as either **`"sql"`** (simple retrieval, counting, listing) or **`"analytics"`** (statistics, trends, outliers, charts) and routes it accordingly.

### System Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────────┐
│                         FRONTEND (React)                              │
│                                                                       │
│  App.js                                                               │
│   ├── useSendMessage → POST /query    (SQL or routed analytics)       │
│   └── analyzeQuery   → POST /analyze  (analytics-only endpoint)       │
│                                                                       │
│  Widgets: TableWidget · AggregationWidget · ChartWidget (NEW)         │
└──────────────────────────────────────────────────────────────────────┘
                              │ HTTP
┌──────────────────────────────────────────────────────────────────────┐
│                         BACKEND (FastAPI)                             │
│                                                                       │
│  main.py                                                              │
│   ├── POST /query    → trace_agent_run()   → LangGraph Workflow       │
│   ├── POST /analyze  → trace_analysis_run() → LangGraph Workflow      │
│   ├── GET  /schema   → mcp_server.get_schema()                        │
│   └── GET  /health                                                    │
│                                                                       │
│  LangGraph Workflow (graph/workflow.py)                               │
│   ├── query_router_node  ─────── intent = "sql" ──► sql_node         │
│   │                      ─── intent = "analytics" ──► analysis_node  │
│   ├── sql_node       → SQLAgent → mcp_server.py        (unchanged)   │
│   ├── analysis_node  → AnalysisAgent → 7 tools                       │
│   ├── validation_node  (SQL path only)                                │
│   ├── answer_node    → widget_formatter.py                            │
│   └── feedback_node  → improve_answer_node / error_end_node          │
│                                                                       │
│  Analytics Stack (NEW)                                                │
│   ├── agents/analysis_agent.py   ReAct agent, 7 tools                │
│   ├── analytics_mcp_server.py    Thin Python wrapper (Option B)      │
│   └── analytics/                 Pure functions (no LangChain)        │
│        ├── statistics.py  → compute_descriptive_stats, compute_correlation
│        ├── trends.py      → compute_trend, compute_forecast          │
│        ├── outliers.py    → detect_outliers_iqr, detect_outliers_zscore
│        └── chart_config.py → generate_chart_config                   │
└──────────────────────────────────────────────────────────────────────┘
```

### Key Design Decisions

| Decision                                                                   | Rationale                                                     |
| -------------------------------------------------------------------------- | ------------------------------------------------------------- |
| `query_router` as new LangGraph entry point                                | Single clean door; SQL path is 100% unchanged                 |
| `AnalysisAgent` has access to both `mcp_server` and `analytics_mcp_server` | Analysis must query raw data first, then compute              |
| Pure functions in `analytics/` contain zero LangChain code                 | Future MCP server exposes them directly as tools              |
| `analytics_mcp_server.py` mirrors `mcp_server.py` exactly                  | Drop-in swap when migrating to Option C                       |
| New `AgentState` fields: `intent`, `analysis_result`                       | Clean state separation; backwards-compatible                  |
| `POST /analyze` endpoint bypasses guardrails validation                    | Analytics queries are structured differently from SQL queries |

### Query Routing Logic

When a query arrives at `POST /query`, the `query_router_node` classifies intent using `gpt-4o-mini`:

```
"sql"       → simple data retrieval, counting, listing records
"analytics" → statistics, trends, forecasts, outliers, correlations, charts,
              comparisons over time, averages across segments
```

The `POST /analyze` endpoint **bypasses the router** — intent is pre-set to `"analytics"` in the initial workflow state, making it slightly faster and more reliable for dashboard/report-builder scenarios.

---

## 2. Using the Analysis Agent via the API

### 2.1 `POST /analyze` — Dedicated Analytics Endpoint

**Use this endpoint** when the caller knows in advance that the query is analytical (dashboards, report builders, scheduled jobs).

#### Request

```http
POST http://localhost:8000/analyze
Content-Type: application/json

{
  "query": "Show me the monthly revenue trend for completed orders",
  "context": null
}
```

| Field     | Type     | Required | Description                                   |
| --------- | -------- | -------- | --------------------------------------------- |
| `query`   | `string` | ✅       | Natural language analytical question          |
| `context` | `object` | ❌       | Optional UI context (reserved for future use) |

#### Response

```json
{
  "success": true,
  "answer": "Revenue has grown steadily over the past 12 months, with a monthly slope of $1,234. The trend direction is **up** (r² = 0.91), meaning the linear model explains 91% of the variance...",
  "chart_config": {
    "chart_type": "line",
    "title": "Monthly Revenue Trend",
    "plotly": {
      "data": [
        {
          "type": "scatter",
          "mode": "lines+markers",
          "x": ["2025-01", "2025-02", "2025-03"],
          "y": [41200.0, 43800.0, 46100.0]
        }
      ],
      "layout": {
        "title": "Monthly Revenue Trend",
        "xaxis": { "title": "order_date" },
        "yaxis": { "title": "total_amount" },
        "hovermode": "closest"
      }
    },
    "fallback_table": [
      { "order_date": "2025-01", "total_amount": 41200.0 },
      { "order_date": "2025-02", "total_amount": 43800.0 }
    ]
  },
  "analysis_metadata": {
    "direction": "up",
    "slope_per_period": 1234.5,
    "r_squared": 0.91,
    "period": "month"
  },
  "error": null,
  "trace_id": "req-a1b2c3d4"
}
```

| Field               | Type             | Description                                            |
| ------------------- | ---------------- | ------------------------------------------------------ |
| `success`           | `bool`           | `true` on success                                      |
| `answer`            | `string`         | Natural language summary produced by the agent         |
| `chart_config`      | `object \| null` | Plotly chart configuration (ready to pass to `<Plot>`) |
| `analysis_metadata` | `object \| null` | Structured data from the last analytics tool call      |
| `error`             | `string \| null` | Error message if `success` is `false`                  |
| `trace_id`          | `string`         | Request ID for log correlation                         |

#### Error Response

```json
{
  "success": false,
  "answer": null,
  "chart_config": null,
  "analysis_metadata": null,
  "error": "No data found for the specified query",
  "trace_id": "req-a1b2c3d4"
}
```

---

### 2.2 `POST /query` — General Query Endpoint (with Automatic Routing)

Analytics queries can also be sent through the existing `/query` endpoint. The `query_router_node` automatically classifies and routes them to the analysis pipeline.

```http
POST http://localhost:8000/query
Content-Type: application/json

{
  "query": "show me the revenue trend by month"
}
```

**Note:** This endpoint runs input validation via guardrails before routing, adding ~50ms overhead.

---

### 2.3 Example cURL Requests

#### Trend analysis with chart

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"query": "show me the monthly revenue trend for completed orders"}'
```

#### Descriptive statistics

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"query": "what are the descriptive statistics for order total amounts by customer segment?"}'
```

#### Outlier detection

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"query": "find outlier orders by total_amount using z-score method"}'
```

#### Forecast

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"query": "forecast revenue for the next 3 months based on historical trend"}'
```

#### Correlation

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"query": "what is the correlation between product price and order subtotal?"}'
```

---

### 2.4 Agent Tool Execution Order

The `AnalysisAgent` follows this typical ReAct loop:

```
User Query
    │
    ▼
1. get_schema(table)          → confirm column names and types
    │
    ▼
2. execute_sql(query)         → fetch raw rows (always SELECT + WHERE filters)
    │
    ▼
3–5. One or more analytics tools in sequence:
    ├── compute_stats(...)    → descriptive statistics
    ├── compute_trend(...)    → time-series trend
    ├── compute_forecast(...) → future projections
    ├── detect_outliers(...)  → anomaly identification
    └── generate_chart(...)   → Plotly chart configuration
    │
    ▼
6. Final answer synthesis from all tool results
```

---

## 3. Available Analytics Functions

All analytics functions live in `backend/analytics/`. They are **pure Python functions** — no LangChain, no database, no side effects. They operate on plain Python `List[Dict[str, Any]]` inputs (i.e., the rows returned by `execute_sql`).

### 3.1 `compute_descriptive_stats` — Descriptive Statistics

**Location:** [`backend/analytics/statistics.py`](../backend/analytics/statistics.py)

```python
compute_descriptive_stats(
    data: List[Dict[str, Any]],
    column: str,
    group_by: Optional[str] = None,
) -> Dict[str, Any]
```

Computes count, mean, median, standard deviation, min, max, and 25th/75th percentiles for a numeric column. When `group_by` is specified, returns a per-group breakdown.

**Input:**
| Parameter | Type | Description |
|---|---|---|
| `data` | `list` | SQL result rows as list of dicts |
| `column` | `str` | Numeric column to analyse (e.g. `"total_amount"`) |
| `group_by` | `str \| None` | Categorical column to stratify by (e.g. `"customer_segment"`) |

**Output schema:**

```json
{
  "column": "total_amount",
  "group_by": "customer_segment",
  "overall": {
    "count": 1200,
    "mean": 145.3,
    "median": 132.0,
    "std": 42.1,
    "min": 12.5,
    "max": 899.0,
    "p25": 98.0,
    "p75": 188.5
  },
  "groups": {
    "Premium": {
      "count": 400,
      "mean": 198.5,
      "median": 175.0,
      "std": 55.2,
      "min": 42.0,
      "max": 899.0,
      "p25": 140.0,
      "p75": 240.0
    },
    "Regular": {
      "count": 600,
      "mean": 120.1,
      "median": 112.0,
      "std": 35.8,
      "min": 12.5,
      "max": 550.0,
      "p25": 85.0,
      "p75": 155.0
    }
  }
}
```

---

### 3.2 `compute_correlation` — Pearson Correlation

**Location:** [`backend/analytics/statistics.py`](../backend/analytics/statistics.py)

```python
compute_correlation(
    data: List[Dict[str, Any]],
    col_x: str,
    col_y: str,
) -> Dict[str, Any]
```

Computes Pearson correlation coefficient (r) between two numeric columns, including r², and a human-readable interpretation.

**Interpretation thresholds:**

|             | r                                     | range | Label |
| ----------- | ------------------------------------- | ----- | ----- |
| ≥ 0.80      | strong positive / strong negative     |
| 0.50 – 0.79 | moderate positive / moderate negative |
| 0.30 – 0.49 | weak positive / weak negative         |
| < 0.30      | no correlation                        |

**Output schema:**

```json
{
  "col_x": "price",
  "col_y": "subtotal",
  "r": 0.87,
  "r_squared": 0.76,
  "interpretation": "strong positive",
  "n": 3400
}
```

---

### 3.3 `compute_trend` — Time-Series Trend

**Location:** [`backend/analytics/trends.py`](../backend/analytics/trends.py)

```python
compute_trend(
    data: List[Dict[str, Any]],
    date_col: str,
    value_col: str,
    period: str = "month",   # "day" | "week" | "month" | "quarter"
) -> Dict[str, Any]
```

Fits a least-squares linear regression to time-series data aggregated by the specified period. Determines trend direction and fit quality.

**Direction thresholds:** A trend is called "flat" when the slope is less than 1% of the mean value; otherwise "up" or "down".

**Period key formats:**

| Period      | Format       | Example      |
| ----------- | ------------ | ------------ |
| `"day"`     | `YYYY-MM-DD` | `2025-03-15` |
| `"week"`    | `YYYY-Www`   | `2025-W11`   |
| `"month"`   | `YYYY-MM`    | `2025-03`    |
| `"quarter"` | `YYYY-Qq`    | `2025-Q1`    |

**Output schema:**

```json
{
  "date_col": "order_date",
  "value_col": "total_amount",
  "period": "month",
  "direction": "up",
  "slope_per_period": 1234.5,
  "r_squared": 0.91,
  "series": [
    { "period": "2025-01", "value": 41200.0 },
    { "period": "2025-02", "value": 43800.0 },
    { "period": "2025-03", "value": 46100.0 }
  ]
}
```

**Edge cases:**

- Returns `"direction": "insufficient data"` when fewer than 2 aggregate periods are available.
- Invalid date strings are silently skipped.

---

### 3.4 `compute_forecast` — Linear Forecast

**Location:** [`backend/analytics/trends.py`](../backend/analytics/trends.py)

```python
compute_forecast(
    data: List[Dict[str, Any]],
    date_col: str,
    value_col: str,
    periods_ahead: int = 3,
    period: str = "month",
) -> Dict[str, Any]
```

Extends the linear trend `periods_ahead` steps into the future. Internally calls `compute_trend` and then projects future values from the last historical data point using the fitted slope.

**Confidence levels (based on r²):**

| r²      | Confidence |
| ------- | ---------- |
| > 0.80  | `"high"`   |
| > 0.50  | `"medium"` |
| ≤ 0.50  | `"low"`    |
| No data | `"none"`   |

**Output schema:**

```json
{
  "historical": [
    { "period": "2025-01", "value": 41200.0 },
    { "period": "2025-02", "value": 43800.0 }
  ],
  "forecast": [
    { "period": "2025-04", "value": 48320.0, "is_forecast": true },
    { "period": "2025-05", "value": 49554.5, "is_forecast": true },
    { "period": "2025-06", "value": 50789.0, "is_forecast": true }
  ],
  "method": "linear_regression",
  "confidence": "high"
}
```

**Edge case:** Returns empty `historical` and `forecast` lists when insufficient data is available — does **not** raise an exception.

---

### 3.5 `detect_outliers_iqr` — IQR Outlier Detection

**Location:** [`backend/analytics/outliers.py`](../backend/analytics/outliers.py)

```python
detect_outliers_iqr(
    data: List[Dict[str, Any]],
    column: str,
    id_col: str = "id",
) -> Dict[str, Any]
```

Detects outliers using the interquartile range (IQR) method. A value is an outlier if it falls below `Q1 − 1.5 × IQR` or above `Q3 + 1.5 × IQR`.

**Output schema:**

```json
{
  "column": "total_amount",
  "method": "iqr",
  "q1": 98.0,
  "q3": 188.5,
  "iqr": 90.5,
  "lower_fence": -37.75,
  "upper_fence": 324.25,
  "outlier_count": 5,
  "outlier_pct": 4.2,
  "outliers": [
    { "id": 42, "value": 899.0, "direction": "high" },
    { "id": 87, "value": 1200.0, "direction": "high" }
  ]
}
```

---

### 3.6 `detect_outliers_zscore` — Z-Score Outlier Detection

**Location:** [`backend/analytics/outliers.py`](../backend/analytics/outliers.py)

```python
detect_outliers_zscore(
    data: List[Dict[str, Any]],
    column: str,
    id_col: str = "id",
    threshold: float = 3.0,
) -> Dict[str, Any]
```

Detects outliers using z-scores (number of standard deviations from the mean). Rows with `|z| > threshold` are flagged.

**Output schema:**

```json
{
  "column": "total_amount",
  "method": "zscore",
  "mean": 145.3,
  "std": 42.1,
  "threshold": 3.0,
  "outlier_count": 3,
  "outlier_pct": 2.5,
  "outliers": [
    { "id": 87, "value": 271.6, "z_score": 3.05, "direction": "high" },
    { "id": 12, "value": 19.8, "z_score": -3.0, "direction": "low" }
  ]
}
```

---

### 3.7 `generate_chart_config` — Plotly Chart Configuration

**Location:** [`backend/analytics/chart_config.py`](../backend/analytics/chart_config.py)

Generates a Plotly-compatible chart configuration. See [Section 4](#4-chart-configuration-options) for full details.

---

## 4. Chart Configuration Options

`generate_chart_config` produces Plotly-compatible JSON ready to pass directly to the `<Plot>` React component.

```python
generate_chart_config(
    data: List[Dict[str, Any]],
    chart_type: str,
    x_col: str,
    y_col: str,
    title: Optional[str] = None,
    color_col: Optional[str] = None,
    orientation: str = "v",          # "v" (vertical) | "h" (horizontal)
) -> Dict[str, Any]
```

### 4.1 Supported Chart Types

| `chart_type`  | Plotly trace type               | Best for                                |
| ------------- | ------------------------------- | --------------------------------------- |
| `"bar"`       | `bar`                           | Category comparisons, grouped bars      |
| `"line"`      | `scatter` (mode: lines+markers) | Time-series trends                      |
| `"scatter"`   | `scatter` (mode: markers)       | Correlation / distribution              |
| `"pie"`       | `pie`                           | Part-to-whole proportions               |
| `"histogram"` | `histogram`                     | Value distribution                      |
| `"box"`       | `box`                           | Statistical distribution with quartiles |

### 4.2 Color Grouping (`color_col`)

When `color_col` is specified, the function groups data by the values in that column and creates **one trace per group**. Supported for: `bar`, `line`, `scatter`, `box`.

```python
# Example: revenue by month, grouped by customer_segment
generate_chart_config(
    data=rows,
    chart_type="bar",
    x_col="order_month",
    y_col="total_revenue",
    title="Monthly Revenue by Segment",
    color_col="customer_segment"
)
```

### 4.3 Full Output Schema

```json
{
  "chart_type": "bar",
  "title": "Monthly Revenue by Segment",
  "plotly": {
    "data": [
      {
        "type": "bar",
        "name": "Premium",
        "x": ["2025-01", "2025-02", "2025-03"],
        "y": [18500.0, 19200.0, 21000.0],
        "orientation": "v"
      },
      {
        "type": "bar",
        "name": "Regular",
        "x": ["2025-01", "2025-02", "2025-03"],
        "y": [12300.0, 13100.0, 14200.0],
        "orientation": "v"
      }
    ],
    "layout": {
      "title": "Monthly Revenue by Segment",
      "xaxis": { "title": "order_month" },
      "yaxis": { "title": "total_revenue" },
      "margin": { "l": 50, "r": 50, "b": 50, "t": 80, "pad": 4 },
      "hovermode": "closest"
    }
  },
  "fallback_table": [
    {
      "order_month": "2025-01",
      "total_revenue": 18500.0,
      "customer_segment": "Premium"
    }
  ]
}
```

### 4.4 Graceful Degradation — `fallback_table`

Every chart config includes a `fallback_table` key containing the raw filtered data as a list of dicts. The frontend `ChartWidget` renders this as a `TableWidget` when `plotly.data` is empty.

### 4.5 Chart-Specific Layout Additions

| Chart type  | Extra layout keys                        |
| ----------- | ---------------------------------------- |
| `pie`       | `showlegend: true`                       |
| `histogram` | `bargap: 0.05`, y-axis shows probability |
| `box`       | `boxpoints: "outliers"` on each trace    |

### 4.6 Using Chart Config in the Frontend

```jsx
import Plot from "react-plotly.js";

function ChartWidget({ chart_config }) {
  const { plotly, fallback_table, title } = chart_config;

  if (!plotly?.data?.length) {
    return <TableWidget data={fallback_table} title={title} />;
  }

  return (
    <Plot
      data={plotly.data}
      layout={plotly.layout}
      useResizeHandler={true}
      style={{ width: "100%" }}
    />
  );
}
```

---

## 5. Integration with the Existing System

### 5.1 LangGraph Workflow Integration

The analytics pipeline is integrated into the existing LangGraph workflow at [`backend/graph/workflow.py`](../backend/graph/workflow.py) as a conditional branch:

```
ENTRY → query_router_node
              │
       ┌──────┴──────┐
  intent="sql"   intent="analytics"
       │               │
    sql_node      analysis_node
       │               │
  validation_node      │
       │               │
       └──────┬────────┘
          answer_node
              │
          feedback_node
```

The `answer_node` reads from **either** `state['sql_result']` or `state['analysis_result']` based on `state['intent']`, keeping both paths served by a single shared tail.

### 5.2 Extended `AgentState`

Two new fields were added to `AgentState` (backwards-compatible):

```python
class AgentState(TypedDict):
    query: str
    intent: str                                                      # NEW: "sql" | "analytics"
    sql_result: Annotated[List[Dict[str, Any]], operator.add]
    analysis_result: Annotated[List[Dict[str, Any]], operator.add]  # NEW
    validation_result: Annotated[List[Dict[str, Any]], operator.add]
    final_answer: str
    errors: Annotated[List[Dict[str, Any]], operator.add]
    feedback_score: int
    feedback_message: str
    feedback_attempt: int
    feedback_exceeded: bool
```

### 5.3 `AnalyticsMCPServer` — The Tool Gateway

[`backend/analytics_mcp_server.py`](../backend/analytics_mcp_server.py) is a **plain Python class** (not an MCP server) that:

- Wraps each pure analytics function with structured error handling
- Returns a consistent `{success, result, error}` envelope matching `mcp_server.py`
- Logs entry, execution time, and result using `log_with_props` and `log_execution_time`
- Is instantiated once as a **module-level singleton**: `analytics_mcp_server = AnalyticsMCPServer()`

```python
# All methods return this envelope:
{
  "success": true | false,
  "result": { ... } | null,
  "error": null | "error message"
}
```

### 5.4 `AnalysisAgent` Tool Belt

The `AnalysisAgent` exposes **7 tools** to the ReAct loop:

| Tool name          | Delegates to                                 | Input                                           |
| ------------------ | -------------------------------------------- | ----------------------------------------------- |
| `get_schema`       | `mcp_server.get_schema(table)`               | `table: str`                                    |
| `execute_sql`      | `mcp_server.execute_query(query)`            | `query: str`                                    |
| `compute_stats`    | `analytics_mcp_server.compute_stats(...)`    | `data_json, column, group_by`                   |
| `compute_trend`    | `analytics_mcp_server.compute_trend(...)`    | `data_json, date_col, value_col, period`        |
| `compute_forecast` | `analytics_mcp_server.compute_forecast(...)` | `data_json, date_col, value_col, periods_ahead` |
| `detect_outliers`  | `analytics_mcp_server.detect_outliers(...)`  | `data_json, column, method`                     |
| `generate_chart`   | `analytics_mcp_server.generate_chart(...)`   | `data_json, chart_type, x_col, y_col, title`    |

**Data passing strategy:** Analytics tools accept `data_json: str` — a JSON-serialised list of dicts — as input. This allows the LLM to pass the `execute_sql` output directly to any analytics tool without complex multi-argument parsing. The tools automatically handle the `{"success": true, "data": [...]}` wrapper format returned by `execute_sql`.

### 5.5 Observability

All analytics operations are observable via **Langfuse**:

- `/analyze` requests appear under the **"DataChat Analysis"** trace name
- Each of the 7 tool calls appears as a child span
- All spans carry `request_id` for log correlation
- Analytics traces are tagged `query_type: "analysis"`, SQL traces are `query_type: "sql"`

To view traces: open Langfuse → Traces → filter by `query_type = analysis`.

### 5.6 Widget System Integration

The `answer_node` detects `chart_config` in analysis results and calls:

```python
WidgetFormatter.format_as_chart(chart_config, query)
```

This returns a `{"type": "chart", ...}` widget payload, which the frontend `WidgetRegistry` maps to `ChartWidget`.

**Widget type reference (updated):**

| `type`           | Widget Component        | Triggered by                        |
| ---------------- | ----------------------- | ----------------------------------- |
| `"table"`        | `TableWidget`           | SQL SELECT with multiple rows       |
| `"aggregation"`  | `AggregationWidget`     | COUNT/SUM/AVG scalar result         |
| `"comparison"`   | `ComparisonWidget`      | Two-value comparison                |
| `"chart"`        | `ChartWidget` (**NEW**) | Analysis result with `chart_config` |
| `"text"`         | `TextWidget`            | Simple text answer                  |
| `"options"`      | `OptionsWidget`         | Disambiguation prompt               |
| `"confirmation"` | `ConfirmationWidget`    | Action confirmation                 |

---

## 6. Future Migration Path to MCP (Option C)

The current implementation uses a **plain Python class wrapper (Option B)** that is intentionally structured to make migration to a proper Anthropic MCP server (Option C) a two-step mechanical change, not a rewrite.

### Why Option B Now

| Factor        | Option B (current)        | Option C (future)                            |
| ------------- | ------------------------- | -------------------------------------------- |
| Dependencies  | Zero new deps             | Requires `mcp` SDK package                   |
| Complexity    | Plain Python class        | MCP client/server protocol + stdio transport |
| Debuggability | Standard Python debugging | Requires MCP tooling                         |
| Performance   | In-process call           | Out-of-process via stdio                     |
| Readiness     | ✅ Implemented            | ⏳ Sprint `feature/phase-mcp-migration`      |

### Migration Step 1 — Replace `analytics_mcp_server.py`

The current Option B class becomes an MCP server by swapping method decorators:

```python
# BEFORE (Option B — current implementation)
class AnalyticsMCPServer:
    def compute_stats(self, data, column, group_by=None):
        return {
            "success": True,
            "result": compute_descriptive_stats(data, column, group_by),
            "error": None
        }

# AFTER (Option C — future sprint)
from mcp.server import Server
from mcp.types import Tool

server = Server("analytics")

@server.tool("compute_stats")
async def compute_stats(data: list, column: str, group_by: str = None):
    return compute_descriptive_stats(data, column, group_by)
    # ↑ Pure function in analytics/ is NEVER changed
```

All `# MCP-MIGRATION:` comments in `analytics_mcp_server.py` document exactly which decorator each method maps to.

### Migration Step 2 — Update `analysis_agent.py` Tool Binding

```python
# BEFORE (Option B) — direct method call via Tool wrapper
Tool(name="compute_stats", func=analytics_mcp_server.compute_stats, ...)

# AFTER (Option C) — MCP client integration
from langchain_mcp_adapters.client import MultiServerMCPClient

client = MultiServerMCPClient({
    "analytics": {
        "command": "python",
        "args": ["-m", "analytics_mcp_server"]
    }
})
mcp_tools = await client.get_tools()  # replaces _create_tools()
```

### What Never Changes

The `analytics/` pure functions (`statistics.py`, `trends.py`, `outliers.py`, `chart_config.py`) are **completely untouched** in both migration steps. This is the core design guarantee.

```
analytics/ pure functions
    └── Never change across Option A, B, or C
```

---

## 7. Database Schema Reference

The analysis agent works against a MySQL e-commerce database with five tables.

```
categories
  id           INT PK
  name         VARCHAR
  description  TEXT
  created_at   DATETIME

products
  id              INT PK
  name            VARCHAR
  category_id     INT FK → categories.id
  price           DECIMAL    ← numeric
  cost            DECIMAL    ← numeric (profit_margin = price − cost)
  stock_quantity  INT        ← numeric
  is_active       TINYINT    ← categorical (1=active, 0=inactive)
  created_at      DATETIME

customers
  id                INT PK
  name              VARCHAR
  email             VARCHAR
  country           VARCHAR   ← categorical
  state             VARCHAR   ← categorical
  city              VARCHAR   ← categorical
  registration_date DATE      ← temporal
  customer_segment  ENUM('Premium','Regular','Budget')  ← categorical
  lifetime_value    DECIMAL   ← numeric
  created_at        DATETIME  ← temporal

orders
  id               INT PK
  customer_id      INT FK → customers.id
  order_date       DATE      ← temporal (primary date for revenue trends)
  status           ENUM('pending','completed','cancelled','refunded')  ← categorical
  total_amount     DECIMAL   ← numeric (use WHERE status='completed' for revenue)
  shipping_cost    DECIMAL   ← numeric
  tax_amount       DECIMAL   ← numeric
  discount_amount  DECIMAL   ← numeric
  payment_method   VARCHAR   ← categorical
  created_at       DATETIME  ← temporal
  completed_at     DATETIME  ← temporal

order_items
  id               INT PK
  order_id         INT FK → orders.id
  product_id       INT FK → products.id
  quantity         INT     ← numeric
  unit_price       DECIMAL ← numeric
  discount_percent DECIMAL ← numeric
  subtotal         DECIMAL ← numeric
  created_at       DATETIME
```

### Common Analysis Patterns

| Question type      | SQL filter                                     | Analytics function                                                    |
| ------------------ | ---------------------------------------------- | --------------------------------------------------------------------- |
| Revenue trend      | `WHERE status='completed'`                     | `compute_trend(date_col="order_date", value_col="total_amount")`      |
| Customer stats     | `JOIN customers`                               | `compute_stats(column="lifetime_value", group_by="customer_segment")` |
| Product margin     | `SELECT price - cost AS margin FROM products`  | `compute_stats(column="margin")`                                      |
| Outlier orders     | `SELECT id, total_amount FROM orders`          | `detect_outliers(column="total_amount", method="iqr")`                |
| Price vs. subtotal | `SELECT unit_price, subtotal FROM order_items` | `compute_correlation(col_x="unit_price", col_y="subtotal")`           |

---

## 8. File Reference

| File                                                                                                        | Role                                                        |
| ----------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| [`backend/agents/analysis_agent.py`](../backend/agents/analysis_agent.py)                                   | ReAct agent with 7 tools, `AnalysisAgent.run()`             |
| [`backend/analytics_mcp_server.py`](../backend/analytics_mcp_server.py)                                     | Option B wrapper, 5 MCP-ready methods                       |
| [`backend/analytics/__init__.py`](../backend/analytics/__init__.py)                                         | Package exports for all pure functions                      |
| [`backend/analytics/statistics.py`](../backend/analytics/statistics.py)                                     | `compute_descriptive_stats`, `compute_correlation`          |
| [`backend/analytics/trends.py`](../backend/analytics/trends.py)                                             | `compute_trend`, `compute_forecast`                         |
| [`backend/analytics/outliers.py`](../backend/analytics/outliers.py)                                         | `detect_outliers_iqr`, `detect_outliers_zscore`             |
| [`backend/analytics/chart_config.py`](../backend/analytics/chart_config.py)                                 | `generate_chart_config`                                     |
| [`backend/graph/workflow.py`](../backend/graph/workflow.py)                                                 | Extended workflow with `query_router_node`, `analysis_node` |
| [`backend/graph/nodes/analysis_node.py`](../backend/graph/nodes/analysis_node.py)                           | LangGraph node calling `AnalysisAgent`                      |
| [`backend/graph/nodes/query_router_node.py`](../backend/graph/nodes/query_router_node.py)                   | LLM-based intent classifier                                 |
| [`backend/main.py`](../backend/main.py)                                                                     | FastAPI app with `POST /analyze` endpoint                   |
| [`backend/observability/tracing.py`](../backend/observability/tracing.py)                                   | `trace_analysis_run()` with Langfuse                        |
| [`backend/widget_formatter.py`](../backend/widget_formatter.py)                                             | `format_as_chart()` for chart widget output                 |
| [`frontend/src/components/widgets/ChartWidget.js`](../frontend/src/components/widgets/ChartWidget.js)       | Plotly React chart renderer                                 |
| [`frontend/src/components/widgets/WidgetRegistry.js`](../frontend/src/components/widgets/WidgetRegistry.js) | Widget type → component mapping                             |
| [`frontend/src/services/api.js`](../frontend/src/services/api.js)                                           | `analyzeQuery()` client function                            |
| [`backend/tests/test_analytics.py`](../backend/tests/test_analytics.py)                                     | Unit tests for pure analytics functions                     |
| [`backend/tests/test_analysis_agent.py`](../backend/tests/test_analysis_agent.py)                           | Integration tests for the analysis agent                    |
| [`backend/tests/test_integration_analysis.py`](../backend/tests/test_integration_analysis.py)               | End-to-end integration tests                                |
| [`plans/analysis_agent_design.md`](../plans/analysis_agent_design.md)                                       | Original technical design specification                     |
| [`plans/TODO.md`](../plans/TODO.md)                                                                         | Sprint-by-sprint implementation checklist                   |
