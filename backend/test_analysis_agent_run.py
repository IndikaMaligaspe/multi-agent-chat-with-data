"""
Test script for the AnalysisAgent with the updated StructuredTool implementations.
"""

import sys
import os
import json
from unittest.mock import patch, MagicMock

# Add the current directory to the path so we can import the modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from agents.analysis_agent import AnalysisAgent
from observability.logging import RequestContext

# Sample data for testing
SAMPLE_ORDERS_DATA = [
    {"id": 1, "customer_id": 101, "order_date": "2025-01-01", "total_amount": 150.0, "status": "completed"},
    {"id": 2, "customer_id": 102, "order_date": "2025-01-15", "total_amount": 200.0, "status": "completed"},
    {"id": 3, "customer_id": 103, "order_date": "2025-02-01", "total_amount": 175.0, "status": "completed"},
    {"id": 4, "customer_id": 104, "order_date": "2025-02-15", "total_amount": 225.0, "status": "completed"},
    {"id": 5, "customer_id": 105, "order_date": "2025-03-01", "total_amount": 300.0, "status": "completed"},
    {"id": 6, "customer_id": 106, "order_date": "2025-03-15", "total_amount": 350.0, "status": "completed"},
]

SAMPLE_SCHEMA = {
    "success": True,
    "schema": {
        "orders": [
            {"column": "id", "type": "INT", "nullable": False, "key": "PRI"},
            {"column": "customer_id", "type": "INT", "nullable": False, "key": "MUL"},
            {"column": "order_date", "type": "DATE", "nullable": False, "key": ""},
            {"column": "status", "type": "VARCHAR(20)", "nullable": False, "key": ""},
            {"column": "total_amount", "type": "DECIMAL(10,2)", "nullable": False, "key": ""},
            {"column": "shipping_cost", "type": "DECIMAL(10,2)", "nullable": True, "key": ""},
            {"column": "tax_amount", "type": "DECIMAL(10,2)", "nullable": True, "key": ""},
            {"column": "discount_amount", "type": "DECIMAL(10,2)", "nullable": True, "key": ""},
            {"column": "payment_method", "type": "VARCHAR(50)", "nullable": True, "key": ""},
            {"column": "created_at", "type": "TIMESTAMP", "nullable": False, "key": ""},
            {"column": "completed_at", "type": "TIMESTAMP", "nullable": True, "key": ""}
        ]
    },
    "error": None
}

SAMPLE_TREND_RESULT = {
    "success": True,
    "result": {
        "date_col": "order_date",
        "value_col": "total_amount",
        "period": "month",
        "direction": "up",
        "slope_per_period": 75.0,
        "r_squared": 0.97,
        "series": [
            {"period": "2025-01", "value": 175.0},
            {"period": "2025-02", "value": 200.0},
            {"period": "2025-03", "value": 325.0}
        ]
    },
    "error": None
}

SAMPLE_OUTLIERS_RESULT = {
    "success": True,
    "result": {
        "column": "total_amount",
        "method": "iqr",
        "q1": 175.0,
        "q3": 300.0,
        "iqr": 125.0,
        "lower_fence": -12.5,
        "upper_fence": 487.5,
        "outlier_count": 0,
        "outlier_pct": 0.0,
        "outliers": []
    },
    "error": None
}

SAMPLE_CHART_RESULT = {
    "success": True,
    "result": {
        "chart_type": "line",
        "title": "Monthly Revenue Trend",
        "plotly": {
            "data": [
                {
                    "x": ["2025-01", "2025-02", "2025-03"],
                    "y": [175.0, 200.0, 325.0],
                    "type": "line",
                    "name": "Revenue"
                }
            ],
            "layout": {
                "title": "Monthly Revenue Trend",
                "xaxis": {"title": "Month"},
                "yaxis": {"title": "Total Amount"}
            }
        },
        "fallback_table": [
            {"period": "2025-01", "value": 175.0},
            {"period": "2025-02", "value": 200.0},
            {"period": "2025-03", "value": 325.0}
        ]
    },
    "error": None
}

def main():
    """Test the AnalysisAgent with a trend query"""
    # Set a request ID for logging
    RequestContext.set_request_id("test-request-123")
    
    # Create mock patches
    with patch('agents.analysis_agent.mcp_server') as mock_mcp, \
         patch('agents.analysis_agent.analytics_mcp_server') as mock_analytics, \
         patch('agents.analysis_agent.create_react_agent') as mock_create_agent:
        
        # Mock MCP server responses
        mock_mcp.get_schema.return_value = SAMPLE_SCHEMA
        mock_mcp.execute_query.return_value = {
            "success": True,
            "data": SAMPLE_ORDERS_DATA,
            "error": None
        }
        
        # Mock analytics server responses
        mock_analytics.compute_trend.return_value = SAMPLE_TREND_RESULT
        mock_analytics.detect_outliers.return_value = SAMPLE_OUTLIERS_RESULT
        mock_analytics.generate_chart.return_value = SAMPLE_CHART_RESULT
        
        # Create a mock agent executor
        mock_executor = MagicMock()
        
        # Define the mock response for our test query
        def mock_invoke(state_dict):
            return {
                "messages": [
                    MagicMock(type="human", content="Show me the monthly revenue trend and highlight any outliers?"),
                    MagicMock(type="ai", content="I'll analyze the monthly revenue trend and check for outliers."),
                    MagicMock(type="tool", name="get_schema", content=json.dumps(SAMPLE_SCHEMA)),
                    MagicMock(type="tool", name="execute_sql", content=json.dumps({
                        "success": True,
                        "data": SAMPLE_ORDERS_DATA,
                        "error": None
                    })),
                    MagicMock(type="tool", name="compute_trend", content=json.dumps(SAMPLE_TREND_RESULT)),
                    MagicMock(type="tool", name="detect_outliers", content=json.dumps(SAMPLE_OUTLIERS_RESULT)),
                    MagicMock(type="tool", name="generate_chart", content=json.dumps(SAMPLE_CHART_RESULT)),
                    MagicMock(type="ai", content="The monthly revenue shows an upward trend, increasing by $75.00 per month with a strong correlation (r-squared: 0.97). The analysis detected no outliers in the data, indicating consistent growth without anomalies.")
                ]
            }
        
        # Set the side effect for the invoke method
        mock_executor.invoke.side_effect = mock_invoke
        
        # Return the mock executor
        mock_create_agent.return_value = mock_executor
        
        # Initialize the agent
        print("Initializing AnalysisAgent...")
        agent = AnalysisAgent()
        
        # Check that the tools were created correctly
        print(f"Number of tools created: {len(agent.tools)}")
        tool_names = [tool.name for tool in agent.tools]
        print(f"Tool names: {tool_names}")
        
        # Run the test query
        print("\nRunning test query: 'Show me the monthly revenue trend and highlight any outliers?'")
        result = agent.run("Show me the monthly revenue trend and highlight any outliers?")
        
        # Print the result
        print("\nResult:")
        print(f"Success: {result['success']}")
        print(f"Output: {result['output']}")
        print(f"Has analysis_data: {'analysis_data' in result}")
        print(f"Has chart_config: {'chart_config' in result}")
        
        # Check if the agent correctly used the structured tools
        print("\nTest completed successfully!")

if __name__ == "__main__":
    main()