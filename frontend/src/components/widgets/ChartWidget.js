import React, { useState, useEffect } from "react";
import Plot from "react-plotly.js";
import TableWidget from "./TableWidget";
import "./ChartWidget.css";

/**
 * ChartWidget component for rendering Plotly charts
 *
 * Renders interactive charts using react-plotly.js based on the provided
 * chart configuration. Falls back to a table view if chart data is invalid.
 *
 * @param {Object} props - Component props
 * @param {Object} props.data - Plotly data traces
 * @param {Object} props.layout - Plotly layout configuration
 * @param {string} props.title - Chart title
 * @param {Array} props.fallback_table - Fallback data for table rendering
 * @param {Object} props.metadata - Additional chart metadata
 */
const ChartWidget = ({
  data,
  layout,
  title,
  fallback_table,
  metadata = {},
}) => {
  const [chartWidth, setChartWidth] = useState("100%");
  const [chartHeight, setChartHeight] = useState(400);
  const [error, setError] = useState(null);

  // Normalize: support both flat format (data=traces[], layout={...})
  // and nested format (data={ data: traces[], layout: {...}, title: "...", fallback_table: [...] })
  // WidgetContainer passes the full Plotly object as `data`, so we need to unwrap it.
  const plotlyTraces = Array.isArray(data) ? data : data?.data || [];
  const plotlyLayout =
    layout || (Array.isArray(data) ? {} : data?.layout || {});
  const chartTitle = title || (Array.isArray(data) ? "" : data?.title || "");
  const chartFallbackTable =
    fallback_table || (Array.isArray(data) ? [] : data?.fallback_table || []);

  // Check if we have valid Plotly data
  const hasValidData =
    plotlyTraces && Array.isArray(plotlyTraces) && plotlyTraces.length > 0;
  const hasValidLayout = plotlyLayout && typeof plotlyLayout === "object";

  // Set chart dimensions based on chart type and data size
  useEffect(() => {
    if (hasValidData && hasValidLayout) {
      // Adjust height based on data size
      const dataLength =
        plotlyTraces[0]?.x?.length || plotlyTraces[0]?.y?.length || 0;
      const newHeight = Math.max(400, Math.min(600, 300 + dataLength * 20));
      setChartHeight(newHeight);

      // Adjust width based on container
      setChartWidth("100%");
    }
  }, [data, layout, hasValidData, hasValidLayout]);

  // If we don't have valid chart data, fall back to table view
  if (!hasValidData || !hasValidLayout) {
    // Check if we have fallback table data
    if (
      chartFallbackTable &&
      Array.isArray(chartFallbackTable) &&
      chartFallbackTable.length > 0
    ) {
      return (
        <div className="chart-widget chart-fallback">
          <div className="chart-widget-header">
            <h3>{chartTitle || "Chart Data"}</h3>
            <div className="chart-error-message">
              Chart visualization unavailable. Showing data in table format.
            </div>
          </div>
          <TableWidget
            data={{
              rows: chartFallbackTable,
              columns: Object.keys(chartFallbackTable[0]),
            }}
          />
        </div>
      );
    }

    // No valid data at all
    return (
      <div className="chart-widget chart-error">
        <div className="chart-widget-header">
          <h3>{chartTitle || "Chart"}</h3>
        </div>
        <div className="chart-error-content">
          Unable to render chart: Invalid or missing chart data
        </div>
      </div>
    );
  }

  // Merge default layout with provided layout
  const defaultLayout = {
    autosize: true,
    margin: { l: 50, r: 30, t: 50, b: 50 },
    title: chartTitle || "",
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: {
      family: "Arial, sans-serif",
    },
    modebar: {
      orientation: "v",
    },
  };

  const mergedLayout = { ...defaultLayout, ...plotlyLayout };

  // Default config for Plotly
  const config = {
    displayModeBar: true,
    responsive: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["lasso2d", "select2d"],
  };

  return (
    <div className="chart-widget">
      <div className="chart-widget-header">
        {chartTitle && <h3>{chartTitle}</h3>}
      </div>
      <div className="chart-container">
        <Plot
          data={plotlyTraces}
          layout={mergedLayout}
          config={config}
          useResizeHandler={true}
          style={{ width: chartWidth, height: chartHeight }}
          onError={(err) => setError(err)}
        />
      </div>
      {error && (
        <div className="chart-error-message">
          Error rendering chart: {error.message}
        </div>
      )}
    </div>
  );
};

export default ChartWidget;
