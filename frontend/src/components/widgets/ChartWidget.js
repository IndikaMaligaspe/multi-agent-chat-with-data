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

  // Check if we have valid Plotly data
  const hasValidData = data && Array.isArray(data) && data.length > 0;
  const hasValidLayout = layout && typeof layout === "object";

  // Set chart dimensions based on chart type and data size
  useEffect(() => {
    if (hasValidData && hasValidLayout) {
      // Adjust height based on data size
      const dataLength = data[0]?.x?.length || data[0]?.y?.length || 0;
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
      fallback_table &&
      Array.isArray(fallback_table) &&
      fallback_table.length > 0
    ) {
      return (
        <div className="chart-widget chart-fallback">
          <div className="chart-widget-header">
            <h3>{title || "Chart Data"}</h3>
            <div className="chart-error-message">
              Chart visualization unavailable. Showing data in table format.
            </div>
          </div>
          <TableWidget
            data={{
              rows: fallback_table,
              columns: Object.keys(fallback_table[0]),
            }}
          />
        </div>
      );
    }

    // No valid data at all
    return (
      <div className="chart-widget chart-error">
        <div className="chart-widget-header">
          <h3>{title || "Chart"}</h3>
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
    title: title || "",
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: {
      family: "Arial, sans-serif",
    },
    modebar: {
      orientation: "v",
    },
  };

  const mergedLayout = { ...defaultLayout, ...layout };

  // Default config for Plotly
  const config = {
    displayModeBar: true,
    responsive: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["lasso2d", "select2d"],
  };

  return (
    <div className="chart-widget">
      <div className="chart-widget-header">{title && <h3>{title}</h3>}</div>
      <div className="chart-container">
        <Plot
          data={data}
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
