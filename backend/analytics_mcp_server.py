"""
AnalyticsMCPServer
==================
Thin wrapper around the analytics/ pure-function package.
Mirrors the ChatWithDataMCPServer pattern in mcp_server.py.

Option B now: Python class consumed by analysis_agent.py
Option C later: Replace this file with a proper MCP server that registers
               the same method signatures as @tool definitions.

MCP-MIGRATION GUIDE:
  Each public method below maps to one MCP tool:
    self.compute_stats(...)    → @mcp.tool("compute_stats")
    self.compute_trend(...)    → @mcp.tool("compute_trend")
    self.compute_forecast(...) → @mcp.tool("compute_forecast")
    self.detect_outliers(...)  → @mcp.tool("detect_outliers")
    self.generate_chart(...)   → @mcp.tool("generate_chart")
"""

from typing import List, Dict, Any, Optional
import time
import json
from observability.logging import get_logger, log_with_props, log_execution_time, RequestContext

# Import all analytics functions
from analytics import (
    compute_descriptive_stats,
    compute_correlation,
    compute_trend,
    compute_forecast,
    detect_outliers_iqr,
    detect_outliers_zscore,
    generate_chart_config,
)

# Initialize logger
logger = get_logger(__name__)


class AnalyticsMCPServer:
    """
    Tool gateway for analytics operations.
    Instantiate once (singleton at module level) and reuse across requests.
    All methods are thread-safe because they operate on caller-supplied data
    (no mutable shared state).
    """

    # ------------------------------------------------------------------
    # Public MCP tools
    # ------------------------------------------------------------------

    # MCP-MIGRATION: future @mcp.tool("compute_stats")
    # def compute_stats(self, data: List[Dict[str, Any]], column: str, group_by: Optional[str] = None) -> Dict[str, Any]:
    def compute_stats(
        self,
        data: List[Dict[str, Any]],
        column: str,
        group_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        MCP Tool: Compute descriptive statistics for a numeric column.
        Returns: {success, result, error}
        """
        request_id = RequestContext.get_request_id()
        
        log_with_props(logger, "info", "Computing descriptive statistics",
                      column=column,
                      group_by=group_by,
                      data_rows=len(data),
                      request_id=request_id)
        
        try:
            with log_execution_time(logger, "compute_stats_execution"):
                result = compute_descriptive_stats(data, column, group_by)
            
            log_with_props(logger, "info", "Statistics computed successfully",
                          column=column,
                          group_by=group_by,
                          request_id=request_id)
            
            return {
                "success": True,
                "result": result,
                "error": None
            }
        except Exception as e:
            log_with_props(logger, "error", "Error computing statistics",
                          column=column,
                          group_by=group_by,
                          error=str(e),
                          request_id=request_id)
            
            return {
                "success": False,
                "result": None,
                "error": str(e)
            }

    # MCP-MIGRATION: future @mcp.tool("compute_trend")
    # def compute_trend(self, data: List[Dict[str, Any]], date_col: str, value_col: str, period: str = "month") -> Dict[str, Any]:
    def compute_trend(
        self,
        data: List[Dict[str, Any]],
        date_col: str,
        value_col: str,
        period: str = "month",
    ) -> Dict[str, Any]:
        """
        MCP Tool: Fit a linear trend to time-series data.
        Returns: {success, result, error}
        """
        request_id = RequestContext.get_request_id()
        
        log_with_props(logger, "info", "Computing time-series trend",
                      date_col=date_col,
                      value_col=value_col,
                      period=period,
                      data_rows=len(data),
                      request_id=request_id)
        
        try:
            with log_execution_time(logger, "compute_trend_execution"):
                result = compute_trend(data, date_col, value_col, period)
            
            log_with_props(logger, "info", "Trend computed successfully",
                          date_col=date_col,
                          value_col=value_col,
                          period=period,
                          direction=result.get("direction"),
                          request_id=request_id)
            
            return {
                "success": True,
                "result": result,
                "error": None
            }
        except Exception as e:
            log_with_props(logger, "error", "Error computing trend",
                          date_col=date_col,
                          value_col=value_col,
                          period=period,
                          error=str(e),
                          request_id=request_id)
            
            return {
                "success": False,
                "result": None,
                "error": str(e)
            }

    # MCP-MIGRATION: future @mcp.tool("compute_forecast")
    # def compute_forecast(self, data: List[Dict[str, Any]], date_col: str, value_col: str, periods_ahead: int = 3, period: str = "month") -> Dict[str, Any]:
    def compute_forecast(
        self,
        data: List[Dict[str, Any]],
        date_col: str,
        value_col: str,
        periods_ahead: int = 3,
        period: str = "month",
    ) -> Dict[str, Any]:
        """
        MCP Tool: Forecast future values by extending a linear trend.
        Returns: {success, result, error}
        """
        request_id = RequestContext.get_request_id()
        
        log_with_props(logger, "info", "Computing forecast",
                      date_col=date_col,
                      value_col=value_col,
                      periods_ahead=periods_ahead,
                      period=period,
                      data_rows=len(data),
                      request_id=request_id)
        
        try:
            with log_execution_time(logger, "compute_forecast_execution"):
                result = compute_forecast(data, date_col, value_col, periods_ahead, period)
            
            log_with_props(logger, "info", "Forecast computed successfully",
                          date_col=date_col,
                          value_col=value_col,
                          periods_ahead=periods_ahead,
                          period=period,
                          confidence=result.get("confidence"),
                          forecast_points=len(result.get("forecast", [])),
                          request_id=request_id)
            
            return {
                "success": True,
                "result": result,
                "error": None
            }
        except Exception as e:
            log_with_props(logger, "error", "Error computing forecast",
                          date_col=date_col,
                          value_col=value_col,
                          periods_ahead=periods_ahead,
                          period=period,
                          error=str(e),
                          request_id=request_id)
            
            return {
                "success": False,
                "result": None,
                "error": str(e)
            }

    # MCP-MIGRATION: future @mcp.tool("detect_outliers")
    # def detect_outliers(self, data: List[Dict[str, Any]], column: str, method: str = "iqr", id_col: str = "id", zscore_threshold: float = 3.0) -> Dict[str, Any]:
    def detect_outliers(
        self,
        data: List[Dict[str, Any]],
        column: str,
        method: str = "iqr",        # "iqr" | "zscore"
        id_col: str = "id",
        zscore_threshold: float = 3.0,
    ) -> Dict[str, Any]:
        """
        MCP Tool: Detect outlier rows using IQR or z-score method.
        Returns: {success, result, error}
        """
        request_id = RequestContext.get_request_id()
        
        log_with_props(logger, "info", "Detecting outliers",
                      column=column,
                      method=method,
                      id_col=id_col,
                      zscore_threshold=zscore_threshold if method == "zscore" else None,
                      data_rows=len(data),
                      request_id=request_id)
        
        try:
            with log_execution_time(logger, "detect_outliers_execution"):
                if method == "iqr":
                    result = detect_outliers_iqr(data, column, id_col)
                elif method == "zscore":
                    result = detect_outliers_zscore(data, column, id_col, zscore_threshold)
                else:
                    raise ValueError(f"Invalid method: {method}. Must be 'iqr' or 'zscore'")
            
            outlier_count = result.get("outlier_count", 0)
            outlier_pct = result.get("outlier_pct", 0.0)
            
            log_with_props(logger, "info", "Outliers detected successfully",
                          column=column,
                          method=method,
                          outlier_count=outlier_count,
                          outlier_pct=outlier_pct,
                          request_id=request_id)
            
            return {
                "success": True,
                "result": result,
                "error": None
            }
        except Exception as e:
            log_with_props(logger, "error", "Error detecting outliers",
                          column=column,
                          method=method,
                          error=str(e),
                          request_id=request_id)
            
            return {
                "success": False,
                "result": None,
                "error": str(e)
            }

    # MCP-MIGRATION: future @mcp.tool("generate_chart")
    # def generate_chart(self, data: List[Dict[str, Any]], chart_type: str, x_col: str, y_col: str, title: Optional[str] = None, color_col: Optional[str] = None) -> Dict[str, Any]:
    def generate_chart(
        self,
        data: List[Dict[str, Any]],
        chart_type: str,
        x_col: str,
        y_col: str,
        title: Optional[str] = None,
        color_col: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        MCP Tool: Generate a Plotly chart configuration from data.
        Returns: {success, result, error}
        """
        request_id = RequestContext.get_request_id()
        
        log_with_props(logger, "info", "Generating chart configuration",
                      chart_type=chart_type,
                      x_col=x_col,
                      y_col=y_col,
                      title=title,
                      color_col=color_col,
                      data_rows=len(data),
                      request_id=request_id)
        
        try:
            with log_execution_time(logger, "generate_chart_execution"):
                result = generate_chart_config(data, chart_type, x_col, y_col, title, color_col)
            
            log_with_props(logger, "info", "Chart configuration generated successfully",
                          chart_type=chart_type,
                          x_col=x_col,
                          y_col=y_col,
                          title=result.get("title"),
                          request_id=request_id)
            
            return {
                "success": True,
                "result": result,
                "error": None
            }
        except Exception as e:
            log_with_props(logger, "error", "Error generating chart configuration",
                          chart_type=chart_type,
                          x_col=x_col,
                          y_col=y_col,
                          error=str(e),
                          request_id=request_id)
            
            return {
                "success": False,
                "result": None,
                "error": str(e)
            }


# Singleton — same pattern as mcp_server.py
analytics_mcp_server = AnalyticsMCPServer()