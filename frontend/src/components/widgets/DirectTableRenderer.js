import React from "react";

/**
 * A simple direct renderer for tables without using the widget system.
 * This bypasses any potential issues in the widget pipeline.
 */
const DirectTableRenderer = ({ data }) => {
  // Extract data safely
  const headers = data?.headers || data?.columns || [];
  const rows = data?.rows || [];

  // Handle stringified JSON data
  if (
    typeof data === "string" &&
    (data.startsWith("{") || data.startsWith("["))
  ) {
    try {
      const parsedData = JSON.parse(data);
      const parsedHeaders =
        parsedData?.headers ||
        parsedData?.columns ||
        (Array.isArray(parsedData) && parsedData.length > 0
          ? Object.keys(parsedData[0])
          : []);
      const parsedRows =
        parsedData?.rows || (Array.isArray(parsedData) ? parsedData : []);

      if (parsedHeaders.length && parsedRows.length) {
        return <DirectTableRenderer data={parsedData} />;
      }
    } catch (error) {
      console.error(
        "DirectTableRenderer: Failed to parse JSON data:",
        error.message,
      );
    }
  }

  // Simple check if we have valid data
  if (!headers.length || !rows.length) {
    console.warn("DirectTableRenderer: Invalid data — missing headers or rows");
    return (
      <div style={{ padding: "10px", color: "red" }}>
        Invalid table data (missing headers or rows)
      </div>
    );
  }

  return (
    <div
      className="direct-table-renderer"
      style={{
        border: "1px solid #4caf50",
        borderRadius: "4px",
        padding: "10px",
        backgroundColor: "#f8fff8",
        marginBottom: "15px",
      }}
    >
      <div
        style={{
          overflowX: "auto",
        }}
      >
        <table
          style={{
            width: "100%",
            borderCollapse: "collapse",
            fontSize: "13px",
            fontFamily: "monospace",
          }}
        >
          <thead>
            <tr
              style={{
                backgroundColor: "#4caf50",
                color: "white",
              }}
            >
              {headers.map((header, index) => (
                <th
                  key={index}
                  style={{
                    padding: "8px 12px",
                    textAlign: "left",
                    fontWeight: "bold",
                    whiteSpace: "nowrap",
                  }}
                >
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr
                key={rowIndex}
                style={{
                  backgroundColor: rowIndex % 2 === 0 ? "white" : "#f0fff0",
                  borderBottom: "1px solid #c8e6c9",
                }}
              >
                {Array.isArray(row)
                  ? row.map((cell, cellIndex) => (
                      <td
                        key={cellIndex}
                        style={{
                          padding: "6px 12px",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {cell !== null && cell !== undefined
                          ? cell.toString()
                          : ""}
                      </td>
                    ))
                  : headers.map((header, cellIndex) => (
                      <td
                        key={cellIndex}
                        style={{
                          padding: "6px 12px",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {row[header] !== null && row[header] !== undefined
                          ? row[header].toString()
                          : ""}
                      </td>
                    ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div
        style={{
          marginTop: "8px",
          fontSize: "12px",
          color: "#666",
          textAlign: "right",
        }}
      >
        {rows.length} row{rows.length !== 1 ? "s" : ""}
      </div>
    </div>
  );
};

export default DirectTableRenderer;
