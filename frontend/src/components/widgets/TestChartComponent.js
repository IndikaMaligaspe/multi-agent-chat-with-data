import React, { useState } from "react";
import ChartWidget from "./ChartWidget";

/**
 * Test component for demonstrating ChartWidget functionality
 *
 * This component provides sample chart data for different chart types
 * to test the ChartWidget implementation.
 */
const TestChartComponent = () => {
  const [chartType, setChartType] = useState("bar");

  // Sample data for different chart types
  const chartData = {
    bar: {
      data: [
        {
          x: ["Jan", "Feb", "Mar", "Apr", "May"],
          y: [20, 14, 25, 16, 18],
          type: "bar",
          name: "Revenue",
          marker: { color: "#3498db" },
        },
        {
          x: ["Jan", "Feb", "Mar", "Apr", "May"],
          y: [12, 18, 29, 22, 15],
          type: "bar",
          name: "Expenses",
          marker: { color: "#e74c3c" },
        },
      ],
      layout: {
        title: "Monthly Revenue vs Expenses",
        barmode: "group",
        xaxis: { title: "Month" },
        yaxis: { title: "Amount ($)" },
      },
      title: "Bar Chart Example",
      fallback_table: [
        { month: "Jan", revenue: 20, expenses: 12 },
        { month: "Feb", revenue: 14, expenses: 18 },
        { month: "Mar", revenue: 25, expenses: 29 },
        { month: "Apr", revenue: 16, expenses: 22 },
        { month: "May", revenue: 18, expenses: 15 },
      ],
    },
    line: {
      data: [
        {
          x: ["2025-01", "2025-02", "2025-03", "2025-04", "2025-05", "2025-06"],
          y: [10, 15, 13, 17, 18, 24],
          type: "scatter",
          mode: "lines+markers",
          name: "Trend",
          line: { shape: "spline", width: 3, color: "#2ecc71" },
        },
      ],
      layout: {
        title: "Monthly Sales Trend",
        xaxis: { title: "Month" },
        yaxis: { title: "Sales" },
      },
      title: "Line Chart Example",
      fallback_table: [
        { month: "2025-01", sales: 10 },
        { month: "2025-02", sales: 15 },
        { month: "2025-03", sales: 13 },
        { month: "2025-04", sales: 17 },
        { month: "2025-05", sales: 18 },
        { month: "2025-06", sales: 24 },
      ],
    },
    scatter: {
      data: [
        {
          x: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
          y: [2, 3, 5, 7, 11, 13, 17, 19, 23, 29],
          type: "scatter",
          mode: "markers",
          marker: {
            size: 12,
            color: "#9b59b6",
            opacity: 0.7,
          },
        },
      ],
      layout: {
        title: "Data Point Distribution",
        xaxis: { title: "X Value" },
        yaxis: { title: "Y Value" },
      },
      title: "Scatter Plot Example",
      fallback_table: [
        { x: 1, y: 2 },
        { x: 2, y: 3 },
        { x: 3, y: 5 },
        { x: 4, y: 7 },
        { x: 5, y: 11 },
        { x: 6, y: 13 },
        { x: 7, y: 17 },
        { x: 8, y: 19 },
        { x: 9, y: 23 },
        { x: 10, y: 29 },
      ],
    },
    pie: {
      data: [
        {
          values: [35, 25, 20, 15, 5],
          labels: ["Product A", "Product B", "Product C", "Product D", "Other"],
          type: "pie",
          hole: 0.4,
          marker: {
            colors: ["#3498db", "#2ecc71", "#f1c40f", "#e74c3c", "#95a5a6"],
          },
        },
      ],
      layout: {
        title: "Product Sales Distribution",
      },
      title: "Pie Chart Example",
      fallback_table: [
        { product: "Product A", percentage: 35 },
        { product: "Product B", percentage: 25 },
        { product: "Product C", percentage: 20 },
        { product: "Product D", percentage: 15 },
        { product: "Other", percentage: 5 },
      ],
    },
  };

  // Get the current chart data based on selected type
  const currentChart = chartData[chartType] || chartData.bar;

  return (
    <div
      className="test-chart-container"
      style={{ maxWidth: "800px", margin: "20px auto", padding: "20px" }}
    >
      <h2>Chart Widget Test</h2>

      <div className="chart-type-selector" style={{ marginBottom: "20px" }}>
        <label htmlFor="chart-type">Select Chart Type: </label>
        <select
          id="chart-type"
          value={chartType}
          onChange={(e) => setChartType(e.target.value)}
          style={{ padding: "8px", marginLeft: "10px" }}
        >
          <option value="bar">Bar Chart</option>
          <option value="line">Line Chart</option>
          <option value="scatter">Scatter Plot</option>
          <option value="pie">Pie Chart</option>
        </select>
      </div>

      <div className="chart-display">
        <ChartWidget
          data={currentChart.data}
          layout={currentChart.layout}
          title={currentChart.title}
          fallback_table={currentChart.fallback_table}
        />
      </div>

      <div className="test-controls" style={{ marginTop: "20px" }}>
        <button
          onClick={() => setChartType("bar")}
          style={{ margin: "0 5px", padding: "8px 12px" }}
        >
          Bar Chart
        </button>
        <button
          onClick={() => setChartType("line")}
          style={{ margin: "0 5px", padding: "8px 12px" }}
        >
          Line Chart
        </button>
        <button
          onClick={() => setChartType("scatter")}
          style={{ margin: "0 5px", padding: "8px 12px" }}
        >
          Scatter Plot
        </button>
        <button
          onClick={() => setChartType("pie")}
          style={{ margin: "0 5px", padding: "8px 12px" }}
        >
          Pie Chart
        </button>
      </div>

      <div
        className="test-info"
        style={{
          marginTop: "20px",
          padding: "15px",
          backgroundColor: "#f8f9fa",
          borderRadius: "5px",
        }}
      >
        <h3>Test Information</h3>
        <p>
          This component demonstrates the ChartWidget with different chart
          types.
        </p>
        <p>
          Current chart type: <strong>{chartType}</strong>
        </p>
        <p>The ChartWidget handles:</p>
        <ul>
          <li>Rendering Plotly charts</li>
          <li>Responsive sizing</li>
          <li>Fallback to table view if chart data is invalid</li>
          <li>Error handling</li>
        </ul>
      </div>
    </div>
  );
};

export default TestChartComponent;
