# DataChat

> **Natural language interface for your data** — Ask questions in plain English and get instant answers, charts, and statistical insights from your database.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Built With Spec Driven Development](#built-with-spec-driven-development)
3. [System Architecture](#system-architecture)
4. [Key Components](#key-components)
5. [Prerequisites](#prerequisites)
6. [Setup & Installation](#setup--installation)
7. [Configuration](#configuration)
8. [Running the Application](#running-the-application)
9. [Usage Examples](#usage-examples)
10. [API Reference](#api-reference)
11. [Adding a New Agent](#adding-a-new-agent)
12. [Development Guidelines](#development-guidelines)
13. [Testing](#testing)
14. [Observability](#observability)
15. [Project Structure](#project-structure)

---

## Project Overview

DataChat is an AI-powered data exploration tool that enables non-technical users to query an e-commerce database using plain English. Instead of writing SQL, users type questions into a chat interface and receive structured answers — including data tables, interactive charts, statistical summaries, and trend analyses.

### What makes DataChat different?

| Feature                 | Description                                                                               |
| ----------------------- | ----------------------------------------------------------------------------------------- |
| **Multi-agent routing** | Automatically selects the best agent (SQL, Analytics, or Forecast) based on query intent  |
| **Reactive UI widgets** | Answers render as rich widgets: tables, bar/line charts, KPI cards, and comparison panels |
| **Statistical depth**   | Built-in outlier detection, descriptive statistics, and time-series trend analysis        |
| **Safety-first**        | SQL injection prevention and guardrails validation on every incoming query                |
| **Full observability**  | Structured JSON logging with request tracing via Langfuse                                 |

### Target domain

DataChat is pre-configured for an **e-commerce database** containing:

- `categories`, `products` — product catalogue with pricing and stock
- `customers` — customer profiles, segments, and lifetime value
- `orders`, `order_items` — transactional data with status, payments, and discounts

---

## Built With Spec Driven Development

DataChat was built **entirely** using **Spec Driven Development (SDD)** with **Agentic Code tools**, orchestrated through the **Boomerang workflow** inside [Roo Code](https://roo.ai).

### What is Spec Driven Development?

Spec Driven Development is a methodology where every feature begins as a precise, human-readable specification before a single line of code is written. Rather than jumping straight into implementation, each component is defined in terms of:

- **Purpose** — what problem it solves
- **Inputs and outputs** — exact contracts for functions, API endpoints, and agent tools
- **Behaviour rules** — edge cases, error handling, and security constraints
- **Acceptance criteria** — testable conditions that prove correctness

Specifications were authored in Markdown and stored under `plans/` and `docs/` before any implementation began.

### The Boomerang Workflow

The **Boomerang workflow** is an agentic orchestration pattern where a parent **Orchestrator** agent decomposes a high-level specification into discrete sub-tasks, delegates each sub-task to a specialised child agent (coder, reviewer, tester), and collects the results back — like a boomerang returning to its origin.

```
                        ┌─────────────────────────────┐
                        │     Orchestrator Agent       │
                        │  (reads specs, assigns tasks) │
                        └───────────┬─────────────────┘
                ┌──────────────┬────┴────────┬──────────────┐
                ▼              ▼             ▼              ▼
          ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐
          │  Coder   │  │ Reviewer │  │  Tester  │  │  Docs    │
          │  Agent   │  │  Agent   │  │  Agent   │  │  Agent   │
          └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘
               │             │             │              │
               └─────────────┴─────────────┴──────────────┘
                                    │
                                    ▼
                        ┌─────────────────────┐
                        │   Results merged    │
                        │  back to Orchestrator│
                        └─────────────────────┘
```

### How DataChat was built

| Phase                      | Spec                                           | Implementation                                                 |
| -------------------------- | ---------------------------------------------- | -------------------------------------------------------------- |
| **1 — DB + MCP**           | MySQL schema, connection pool spec             | [`mcp_server.py`](backend/mcp_server.py)                       |
| **2 — SQL Agent**          | NL→SQL ReAct agent spec                        | [`agents/sql_agent.py`](backend/agents/sql_agent.py)           |
| **3 — LangGraph Workflow** | State graph spec with nodes and edges          | [`graph/workflow_v2.py`](backend/graph/workflow_v2.py)         |
| **4 — Analytics**          | Statistics, trend, outlier, chart specs        | [`analytics/`](backend/analytics/)                             |
| **5 — Analysis Agent**     | ReAct agent + analytics tool chain spec        | [`agents/analysis_agent.py`](backend/agents/analysis_agent.py) |
| **6 — Agent Registry**     | Zero-touch plugin pattern spec                 | [`agents/registry.py`](backend/agents/registry.py)             |
| **7 — Frontend Widgets**   | Widget type taxonomy and render spec           | [`components/widgets/`](frontend/src/components/widgets/)      |
| **8 — Observability**      | Structured logging + Langfuse tracing spec     | [`observability/`](backend/observability/)                     |
| **9 — Guardrails**         | Input validation and injection prevention spec | [`guardrails_validators.py`](backend/guardrails_validators.py) |

Every spec was validated by the Orchestrator before the Coder agent began writing code. Tests were generated from acceptance criteria in the spec, not retrofitted after the fact.

### Benefits observed

- **Zero regressions** between phases — the spec acted as a contract that downstream components relied on
- **Parallel development** — frontend and backend were built concurrently because their interface was fully specified upfront
- **Consistent patterns** — all agents follow the same `BaseAgent` contract because the pattern was specified once and enforced by the registry
- **Self-documenting code** — docstrings and module headers were generated directly from spec language

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                          React Frontend                              │
│  ┌──────────────┐  ┌───────────────┐  ┌────────────────────────┐   │
│  │  Chat Input  │  │ Message List  │  │     Widget Renderer    │   │
│  └──────┬───────┘  └───────────────┘  │ (Table/Chart/KPI/Text) │   │
│         │                             └────────────────────────┘   │
└─────────┼───────────────────────────────────────────────────────────┘
          │  HTTP POST /query or /analyze
          ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    FastAPI Backend (port 8000)                        │
│  ┌────────────────────┐   ┌──────────────────────────────────────┐  │
│  │ Guardrails / Input │   │         Logging Middleware           │  │
│  │    Validation      │   │   (structured JSON + request-id)     │  │
│  └────────┬───────────┘   └──────────────────────────────────────┘  │
│           │                                                           │
│           ▼                                                           │
│  ┌─────────────────────────────────────────────────────────────────┐ │
│  │               LangGraph Workflow (workflow_v2)                   │ │
│  │                                                                  │ │
│  │  query_router → supervisor → [validator] → answer → feedback    │ │
│  │       │                                        │                 │ │
│  │  intent: sql/analytics/forecast           improve_answer        │ │
│  └──────────────────────────────┬──────────────────────────────────┘ │
│                                 │                                     │
│         ┌───────────────────────┼────────────────────┐               │
│         ▼                       ▼                    ▼               │
│  ┌─────────────┐    ┌──────────────────────┐  ┌──────────────┐      │
│  │  SQL Agent  │    │   Analysis Agent      │  │Forecast Agent│      │
│  │ (ReAct/NL2SQL)│  │ (ReAct + Analytics)  │  │ (time-series)│      │
│  └──────┬──────┘    └──────────┬───────────┘  └──────────────┘      │
│         │                      │                                      │
│         ▼                      ▼                                      │
│  ┌──────────────────┐  ┌─────────────────────────────┐               │
│  │ MCP Server       │  │  Analytics MCP Server        │               │
│  │ (MySQL pool)     │  │  (stats/trends/outliers/charts)│             │
│  └──────┬───────────┘  └──────────────────────────────┘              │
└─────────┼───────────────────────────────────────────────────────────┘
          ▼
    MySQL Database
```

### Request lifecycle

1. **Validation** — the raw query is checked for SQL injection patterns via `guardrails_validators.py`
2. **Routing** — `query_router_node` calls GPT-4o-mini to classify the query as `sql`, `analytics`, or `forecast`
3. **Execution** — `supervisor_node` dispatches to the matching registered agent
4. **Validation (SQL)** — SQL agent results pass through an optional `validation_node`
5. **Answer formatting** — `answer_node` converts agent output into a widget payload
6. **Feedback loop** — `feedback_node` scores answer quality; low-scoring answers trigger `improve_answer_node` (up to 2 retries)
7. **Response** — the FastAPI endpoint returns a JSON widget object to the React frontend

---

## Key Components

### Backend

#### `SQLAgent` ([`backend/agents/sql_agent.py`](backend/agents/sql_agent.py))

Converts natural language to SQL using the ReAct pattern (`create_react_agent` from LangGraph).

**Tools available:**

- `get_schema` — introspects table names, column names, and types
- `execute_sql` — runs a `SELECT` statement against the MySQL connection pool and returns rows as JSON

**Model:** `gpt-4o-mini` (temperature = 0)

---

#### `AnalysisAgent` ([`backend/agents/analysis_agent.py`](backend/agents/analysis_agent.py))

A ReAct agent that fetches raw data and applies statistical analytics tools.

**Tool execution order:**

1. `get_schema` — confirm column names and types
2. `execute_sql` — fetch unaggregated rows (never `GROUP BY` in SQL)
3. `compute_stats` — descriptive statistics for a numeric column
4. `compute_trend` — time-series trend direction and slope
5. `compute_forecast` — project future values
6. `detect_outliers` — flag anomalous rows using IQR
7. `generate_chart` — produce a Plotly JSON config for the frontend

The agent synthesises all tool results into a natural-language answer that includes the chart configuration.

---

#### `ForecastAgent` ([`backend/agents/forecast_agent.py`](backend/agents/forecast_agent.py))

A proof-of-concept agent registered for `forecast`-intent queries. Demonstrates the **zero-touch workflow integration** — adding a new agent requires only creating a new file with the `@register_agent` decorator; `workflow_v2.py` requires no changes.

---

#### `AgentRegistry` ([`backend/agents/registry.py`](backend/agents/registry.py))

A central registry that maps intent strings (e.g., `"sql"`, `"analytics"`) to agent classes. Agents self-register at import time via the `@register_agent(key)` decorator. The registry is warmed up on startup via `AgentRegistry.warm_up()`.

---

#### LangGraph Workflow ([`backend/graph/workflow_v2.py`](backend/graph/workflow_v2.py))

The supervisor-based workflow graph compiled **once** at module import:

| Node             | Responsibility                                                     |
| ---------------- | ------------------------------------------------------------------ |
| `query_router`   | LLM-based intent classification (`sql` / `analytics` / `forecast`) |
| `supervisor`     | Dispatches to the registered agent, sets `needs_validation` flag   |
| `validator`      | Checks SQL agent outputs for correctness (conditional)             |
| `answer`         | Formats agent output into widget-compatible JSON                   |
| `feedback`       | Scores answer quality; routes to `accept`, `improve`, or `fail`    |
| `improve_answer` | Re-invokes the agent with additional context for improvement       |
| `error_end`      | Final fallback when feedback score remains low after retries       |

---

#### MCP Server ([`backend/mcp_server.py`](backend/mcp_server.py))

The `ChatWithDataMCPServer` is a thread-safe MySQL connection pool singleton. It prevents the "Double free of object" crash that occurs when a single `mysql.connector` connection is shared across threads. Pool size is configurable via `MYSQL_POOL_SIZE` (default: 5).

---

#### Analytics MCP Server ([`backend/analytics_mcp_server.py`](backend/analytics_mcp_server.py))

Exposes statistical computation tools consumed by the `AnalysisAgent`:

| Module                                                           | Capability                                             |
| ---------------------------------------------------------------- | ------------------------------------------------------ |
| [`analytics/statistics.py`](backend/analytics/statistics.py)     | Mean, median, std dev, percentiles, distribution shape |
| [`analytics/trends.py`](backend/analytics/trends.py)             | Linear regression slope, R², trend direction           |
| [`analytics/outliers.py`](backend/analytics/outliers.py)         | IQR-based outlier detection with row-level flagging    |
| [`analytics/chart_config.py`](backend/analytics/chart_config.py) | Plotly JSON configuration generation                   |

---

#### Guardrails Validation ([`backend/guardrails_validators.py`](backend/guardrails_validators.py))

Input sanitisation layer that:

- Blocks empty queries
- Detects and rejects SQL injection patterns (e.g., `DROP`, `DELETE`, `--`, `; `)
- Logs all security warnings with request context

---

#### Observability ([`backend/observability/`](backend/observability/))

| Module                                           | Purpose                                                                        |
| ------------------------------------------------ | ------------------------------------------------------------------------------ |
| [`logging.py`](backend/observability/logging.py) | Structured JSON logger with `RequestContext` (request-id, user-id, session-id) |
| [`tracing.py`](backend/observability/tracing.py) | Langfuse tracing integration via `@observe` decorator                          |

Log files are written to [`backend/logs/datachat.log`](backend/logs/datachat.log).

---

### Frontend

Built with **React 19** + **Plotly.js** + **Axios**.

#### Widget System

The frontend renders answers as typed widgets, resolved by [`WidgetRegistry.js`](frontend/src/components/widgets/WidgetRegistry.js):

| Widget               | File                                                                             | Purpose                        |
| -------------------- | -------------------------------------------------------------------------------- | ------------------------------ |
| `TableWidget`        | [`TableWidget.js`](frontend/src/components/widgets/TableWidget.js)               | Paginated data table           |
| `ChartWidget`        | [`ChartWidget.js`](frontend/src/components/widgets/ChartWidget.js)               | Plotly interactive chart       |
| `AggregationWidget`  | [`AggregationWidget.js`](frontend/src/components/widgets/AggregationWidget.js)   | KPI / single-value summary     |
| `ComparisonWidget`   | [`ComparisonWidget.js`](frontend/src/components/widgets/ComparisonWidget.js)     | Side-by-side metric comparison |
| `TextWidget`         | [`TextWidget.js`](frontend/src/components/widgets/TextWidget.js)                 | Markdown-rendered plain text   |
| `OptionsWidget`      | [`OptionsWidget.js`](frontend/src/components/widgets/OptionsWidget.js)           | Interactive choice selector    |
| `ConfirmationWidget` | [`ConfirmationWidget.js`](frontend/src/components/widgets/ConfirmationWidget.js) | Yes/No confirmation prompt     |

#### Custom Hooks

| Hook               | File                                                                       | Purpose                             |
| ------------------ | -------------------------------------------------------------------------- | ----------------------------------- |
| `useChatMessages`  | [`useChatMessages.js`](frontend/src/components/hooks/useChatMessages.js)   | Manages message state               |
| `useSendMessage`   | [`useSendMessage.js`](frontend/src/components/hooks/useSendMessage.js)     | Handles API calls and loading state |
| `useWidgetActions` | [`useWidgetActions.js`](frontend/src/components/hooks/useWidgetActions.js) | Widget interaction callbacks        |

---

## Prerequisites

| Requirement      | Version | Notes                                |
| ---------------- | ------- | ------------------------------------ |
| Python           | ≥ 3.11  | Backend runtime                      |
| Node.js          | ≥ 18    | Frontend build                       |
| MySQL            | ≥ 8.0   | Primary database                     |
| OpenAI API key   | —       | GPT-4o-mini for all LLM calls        |
| Langfuse account | —       | Optional — for tracing/observability |

---

## Setup & Installation

### 1. Clone the repository

```bash
git clone <repository-url>
cd datachat
```

### 2. Backend setup

```bash
# Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install all Python dependencies
pip install -r requirements.txt
```

### 3. Database setup

```bash
# Create the database schema
mysql -u <user> -p < scripts/init_code.sql

# Load sample e-commerce data
mysql -u <user> -p < scripts/data_loader.sql
```

### 4. Frontend setup

```bash
cd frontend
npm install
```

---

## Configuration

Create a `.env` file in the `backend/` directory (copy from `.env.example` if present):

```dotenv
# ── OpenAI ────────────────────────────────────────────────────────────
OPENAI_API_KEY=sk-...

# ── MySQL ─────────────────────────────────────────────────────────────
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=datachat
MYSQL_PASSWORD=your_password
MYSQL_DATABASE=datachat_db
MYSQL_POOL_SIZE=5          # Optional; default 5

# ── Langfuse (optional — traces will be skipped if omitted) ──────────
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com

# ── Logging ───────────────────────────────────────────────────────────
LOG_LEVEL=INFO             # DEBUG | INFO | WARNING | ERROR
```

---

## Running the Application

### Backend (FastAPI + Uvicorn)

```bash
cd backend
python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be available at `http://localhost:8000`.  
Interactive docs: `http://localhost:8000/docs`

### Frontend (React dev server)

```bash
cd frontend
npm start
```

The UI will be available at `http://localhost:3000`.

### Health check

```bash
curl http://localhost:8000/health
# {"status":"healthy"}
```

---

## Usage Examples

### Chat interface

Open `http://localhost:3000` and type any of the following into the chat box:

#### Data retrieval (SQL intent)

```
Show me the top 10 products by revenue
List all orders with status "refunded" in the last 30 days
How many customers are in the Premium segment?
Which products have stock quantity below 10?
```

#### Statistical analysis (Analytics intent)

```
What is the average order value by customer segment?
Show me a trend of monthly revenue for 2024
Are there any outliers in product pricing?
Compare revenue across payment methods with a chart
What is the distribution of order amounts?
```

#### Forecasting (Forecast intent)

```
What will our revenue look like next quarter?
Forecast monthly orders for the next 6 months
Project customer lifetime value growth
```

### REST API usage

#### Standard query endpoint

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Show me top 5 customers by lifetime value"}'
```

**Response:**

```json
{
  "success": true,
  "answer": {
    "type": "table",
    "data": [...],
    "columns": ["name", "country", "customer_segment", "lifetime_value"]
  },
  "trace_id": "abc-123"
}
```

#### Analysis endpoint (with optional context)

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Show revenue trend for 2024 with a line chart",
    "context": {"time_frame": "2024"}
  }'
```

**Response:**

```json
{
  "success": true,
  "answer": "Revenue grew 23% over 2024, peaking in November...",
  "chart_config": {
    "data": [{"type": "scatter", "mode": "lines", "x": [...], "y": [...]}],
    "layout": {"title": "Monthly Revenue 2024"}
  },
  "analysis_metadata": {
    "trend_direction": "increasing",
    "slope": 12500.50,
    "r_squared": 0.94
  }
}
```

---

## API Reference

| Method | Endpoint   | Description                               |
| ------ | ---------- | ----------------------------------------- |
| `GET`  | `/`        | Welcome message                           |
| `GET`  | `/health`  | Health check                              |
| `POST` | `/query`   | Natural language data query (auto-routed) |
| `POST` | `/analyze` | Analytical query with optional context    |

### Widget response types

The `answer` field in `/query` responses is one of:

| `type`        | Contains                         |
| ------------- | -------------------------------- |
| `table`       | `data[]`, `columns[]`            |
| `chart`       | Plotly `data[]`, `layout{}`      |
| `aggregation` | `value`, `label`, `unit`         |
| `comparison`  | `items[]` with labels and values |
| `text`        | Markdown string                  |

---

## Adding a New Agent

DataChat uses a **zero-touch plugin architecture** — adding a new agent requires changes to exactly **two files** and zero changes to the workflow graph.

---

### Step 1 — Create the agent file

Create a new Python file in [`backend/agents/`](backend/agents/) named after the agent's intent (e.g., `recommendation_agent.py`).

```python
# backend/agents/recommendation_agent.py
"""
RecommendationAgent - Agent for product recommendation queries.
"""
from typing import Dict, Any
from agents.base_agent import BaseAgent
from agents.registry import register_agent
from observability.logging import get_logger, log_with_props

logger = get_logger(__name__)

@register_agent("recommendation")        # ← must be a unique registry key
class RecommendationAgent(BaseAgent):

    @property
    def name(self) -> str:
        """Registry key — must match the @register_agent argument above."""
        return "recommendation"

    @property
    def needs_validation(self) -> bool:
        """
        Return True to route the agent's output through validation_node.
        SQL agents need this; most analytical/generative agents do not.
        """
        return False

    def __init__(self):
        """
        Initialise heavy resources once (LLM, tools, connections).
        Called by AgentRegistry.warm_up() at application startup.
        """
        logger.debug("Initializing Recommendation Agent")
        # e.g. self.llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
        # e.g. self.tools = self._create_tools()

    def run(self, query: str) -> Dict[str, Any]:
        """
        Execute the agent logic.

        Args:
            query: The user's natural language question.

        Returns:
            A dict with EXACTLY these keys:
                success (bool)     - True if the agent produced an answer
                output  (str)      - Human-readable result used by answer_node
                error   (str|None) - Error message when success=False, else None
        """
        try:
            log_with_props(logger, "info", "Running recommendation agent",
                           query_length=len(query))

            # ── Your implementation goes here ──────────────────────────
            result = f"Recommended products for: {query}"
            # ──────────────────────────────────────────────────────────

            return {"success": True, "output": result, "error": None}

        except Exception as e:
            log_with_props(logger, "error", "Recommendation agent failed",
                           error=str(e), exc_info=True)
            return {"success": False, "output": "", "error": str(e)}
```

> **Why does this work without touching `workflow_v2.py`?**
> The `supervisor_node` calls `AgentRegistry.get(intent)` with the string classified by the query router. As long as the registry key matches the router's output, the agent is dispatched automatically.

---

### Step 2 — Update the query router prompt

Open [`backend/graph/nodes/query_router_node.py`](backend/graph/nodes/query_router_node.py) and extend the `ROUTER_PROMPT` string to teach the classifier about the new intent:

```python
# Add "recommendation" to the list of intents:
ROUTER_PROMPT = """Classify the user's question as "sql", "analytics", "forecast", or "recommendation".

"sql"            -> simple data retrieval, counting, listing, looking up records
"analytics"      -> statistics, trends, outliers, correlations, charts
"forecast"       -> future predictions, projections, estimated future values
"recommendation" -> product suggestions, personalised recommendations,
                    "what should I buy / use / try" questions

Return ONLY one word: sql  OR  analytics  OR  forecast  OR  recommendation

Question: {query}"""
```

> Update the final `Return ONLY one word:` line to include the new keyword, and add a brief `valid_intents` guard if the node validates the LLM response.

---

### Step 3 — Write a test

Add `backend/tests/test_recommendation_agent.py` with at minimum:

```python
from agents.recommendation_agent import RecommendationAgent

def test_run_returns_success():
    agent = RecommendationAgent()
    result = agent.run("Recommend products for a Premium customer")
    assert result["success"] is True
    assert isinstance(result["output"], str)
    assert result["error"] is None

def test_run_returns_failure_gracefully(monkeypatch):
    agent = RecommendationAgent()
    # Simulate an internal error
    monkeypatch.setattr(agent, "run", lambda q: {"success": False, "output": "", "error": "boom"})
    result = agent.run("any query")
    assert result["success"] is False
    assert result["error"] == "boom"
```

---

### Optional — Use database or analytics tools (ReAct pattern)

To give the agent access to the MySQL database or analytics computations, follow the pattern used in [`sql_agent.py`](backend/agents/sql_agent.py) and [`analysis_agent.py`](backend/agents/analysis_agent.py):

```python
from langchain_openai import ChatOpenAI
from langchain_core.tools import Tool
from langgraph.prebuilt import create_react_agent
from mcp_server import mcp_server                       # MySQL connection pool
from analytics_mcp_server import analytics_mcp_server  # Statistics / chart tools

SYSTEM_PROMPT = """You are a recommendation expert..."""

def __init__(self):
    self.llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    self.tools = [
        Tool(
            name="execute_sql",
            func=mcp_server.execute_query,
            description="Run a SELECT query. Input: SQL string.",
        ),
        # Add analytics tools here if needed
    ]
    self.agent_executor = create_react_agent(
        self.llm, self.tools, prompt=SYSTEM_PROMPT
    )

def run(self, query: str) -> Dict[str, Any]:
    result = self.agent_executor.invoke({"messages": [("user", query)]})
    output = result["messages"][-1].content
    return {"success": True, "output": output, "error": None}
```

---

### Checklist for a production-ready agent

- [ ] `__init__()` initialises all heavy resources (LLM, tools, connections) once
- [ ] `run()` always returns `{"success": bool, "output": str, "error": str|None}`
- [ ] All exceptions are caught inside `run()` and returned as `success=False`
- [ ] Logging uses `log_with_props()` — never bare `print()` or raw f-strings
- [ ] A unit test file exists at `backend/tests/test_<name>_agent.py`
- [ ] The agent is covered by at least one integration test
- [ ] The query router prompt includes the new intent with clear classification rules

---

## Development Guidelines

### Adding a new widget type

1. Create a new React component in `frontend/src/components/widgets/`
2. Register it in [`WidgetRegistry.js`](frontend/src/components/widgets/WidgetRegistry.js)
3. Add the corresponding type to the backend's `answer_node` formatter

### Code conventions

- **Backend:** PEP-8, type hints on all public functions, docstrings on all classes and public methods
- **Frontend:** Functional React components, custom hooks for all stateful logic
- **Logging:** Always use `log_with_props(logger, level, message, **props)` — never `logger.info(f"...")` with raw f-strings for structured fields
- **Error handling:** All agent `run()` methods must return `{"success": False, "error": "<message>"}` on failure — never raise unhandled exceptions to the workflow
- **Database:** Use the connection pool via `mcp_server` singleton — never create standalone `mysql.connector` connections

### Environment secrets

Never commit `.env` files or API keys. Use `python-dotenv` (already wired in the backend) and `.gitignore` exclusions.

---

## Testing

### Backend tests

All tests live in `backend/tests/`. Run with pytest from the `backend/` directory:

```bash
cd backend
python3 -m pytest tests/ -v
```

#### Test modules

| File                                                                         | Covers                                |
| ---------------------------------------------------------------------------- | ------------------------------------- |
| [`test_analysis_agent.py`](backend/tests/test_analysis_agent.py)             | AnalysisAgent unit tests              |
| [`test_analysis_edge_cases.py`](backend/tests/test_analysis_edge_cases.py)   | Edge cases: empty data, null columns  |
| [`test_analytics.py`](backend/tests/test_analytics.py)                       | Statistics, trends, outlier modules   |
| [`test_answer_node.py`](backend/tests/test_answer_node.py)                   | Answer node widget formatting         |
| [`test_base_agent.py`](backend/tests/test_base_agent.py)                     | BaseAgent contract enforcement        |
| [`test_forecast_agent.py`](backend/tests/test_forecast_agent.py)             | ForecastAgent unit tests              |
| [`test_integration_analysis.py`](backend/tests/test_integration_analysis.py) | End-to-end analysis workflow          |
| [`test_registry.py`](backend/tests/test_registry.py)                         | AgentRegistry registration and lookup |
| [`test_workflow_v2.py`](backend/tests/test_workflow_v2.py)                   | Full LangGraph workflow tests         |
| [`test_workflow.py`](backend/tests/test_workflow.py)                         | Legacy workflow tests                 |
| [`smoke_test_analysis.py`](backend/tests/smoke_test_analysis.py)             | Smoke tests against live database     |

#### Run specific test file

```bash
cd backend
python3 -m pytest tests/test_analysis_agent.py -v
```

#### Run smoke tests (requires live database)

```bash
cd backend
python3 tests/smoke_test_analysis.py
```

#### Standalone integration runners

These scripts run workflows directly without pytest:

```bash
cd backend
python3 test_run.py              # SQL agent workflow
python3 test_analysis_agent_run.py  # Analysis agent workflow
python3 test_workflow_run.py     # Full workflow_v2 graph
python3 test_analytics_mcp.py   # Analytics MCP server tools
python3 test_mcp.py              # MySQL MCP server tools
```

### Frontend tests

```bash
cd frontend
npm test
```

Tests use `@testing-library/react` and are located alongside components (`*.test.js`).

---

## Observability

### Structured logging

All backend components log JSON-structured messages. Each request is assigned a `request_id` via `RequestContext`. Example log entry:

```json
{
  "timestamp": "2026-03-23T16:00:00.000Z",
  "level": "INFO",
  "logger": "agents.sql_agent",
  "message": "SQL Agent initialized successfully",
  "model": "gpt-4o-mini",
  "initialization_time_ms": 342.5,
  "tool_count": 2,
  "request_id": "req-abc-123"
}
```

Log output: `backend/logs/datachat.log`

### Langfuse tracing

When Langfuse credentials are configured, every `/query` and `/analyze` call is traced end-to-end. Traces include:

- Full LLM call inputs and outputs
- Tool invocations and latencies
- Agent routing decisions
- Feedback scores

The Langfuse connection is validated at startup. If credentials are missing or invalid, a warning is logged and the application continues without tracing.

---

## Project Structure

```
datachat/
├── README.md
├── requirements.txt
├── .gitignore
│
├── backend/
│   ├── main.py                      # FastAPI application entry point
│   ├── mcp_server.py                # MySQL connection pool (ChatWithDataMCPServer)
│   ├── analytics_mcp_server.py      # Analytics tools MCP server
│   ├── guardrails_validators.py     # Input validation & SQL injection prevention
│   ├── widget_formatter.py          # JSON serialisation helpers
│   ├── json_encoder.py              # Custom FastAPI JSON encoder
│   │
│   ├── agents/
│   │   ├── base_agent.py            # Abstract BaseAgent contract
│   │   ├── registry.py              # @register_agent decorator + AgentRegistry
│   │   ├── sql_agent.py             # NL→SQL ReAct agent
│   │   ├── analysis_agent.py        # Statistical analysis ReAct agent
│   │   └── forecast_agent.py        # Time-series forecast agent (PoC)
│   │
│   ├── graph/
│   │   ├── state.py                 # AgentState TypedDict
│   │   ├── workflow_v2.py           # Supervisor-based LangGraph workflow
│   │   └── nodes/
│   │       ├── query_router_node.py # LLM intent classification
│   │       ├── supervisor_node.py   # Agent dispatch
│   │       ├── validation_node.py   # SQL result validation
│   │       ├── answer_node.py       # Widget formatting
│   │       └── feedback_node.py     # Answer quality scoring
│   │
│   ├── analytics/
│   │   ├── statistics.py            # Descriptive statistics
│   │   ├── trends.py                # Linear regression / trend detection
│   │   ├── outliers.py              # IQR outlier detection
│   │   └── chart_config.py          # Plotly chart config generator
│   │
│   ├── observability/
│   │   ├── logging.py               # Structured logger + RequestContext
│   │   └── tracing.py               # Langfuse @observe tracing
│   │
│   ├── middleware/
│   │   └── logging_middleware.py    # Request/response logging middleware
│   │
│   ├── tests/                       # pytest test suite
│   ├── logs/                        # Runtime log files
│   └── scripts/ → see /scripts/
│
├── frontend/
│   ├── package.json
│   └── src/
│       ├── App.js                   # Root component
│       ├── services/
│       │   └── api.js               # Axios API client
│       ├── components/
│       │   ├── messages/            # Chat message components
│       │   ├── widgets/             # Widget renderer components
│       │   └── hooks/               # React custom hooks
│       └── utils/
│           ├── messageFormatter.js  # Message formatting helpers
│           └── widgetUtils.js       # Widget type utilities
│
├── scripts/
│   ├── init_code.sql                # Database schema DDL
│   └── data_loader.sql              # Sample data seed script
│
├── docs/
│   ├── analysis_agent.md
│   └── datachat_consolidated_documentation.md
│
└── plans/
    ├── analysis_agent_design.md
    └── supervisor_orchestrator_design.md
```

---

## License

This project is proprietary. All rights reserved.
