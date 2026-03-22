"""
Test script for the AnalyticsMCPServer wrapper.
This script verifies that all analytics methods can be called through the wrapper.
"""

import json
from analytics_mcp_server import analytics_mcp_server

def test_analytics_mcp_server():
    """Test all methods of the AnalyticsMCPServer wrapper."""
    
    # Sample data for testing
    sample_data = [
        {"id": 1, "date": "2025-01-01", "value": 100, "category": "A"},
        {"id": 2, "date": "2025-02-01", "value": 120, "category": "A"},
        {"id": 3, "date": "2025-03-01", "value": 140, "category": "A"},
        {"id": 4, "date": "2025-04-01", "value": 130, "category": "B"},
        {"id": 5, "date": "2025-05-01", "value": 150, "category": "B"},
        {"id": 6, "date": "2025-06-01", "value": 200, "category": "B"},
        {"id": 7, "date": "2025-07-01", "value": 500, "category": "C"},  # outlier
    ]
    
    print("\n=== Testing AnalyticsMCPServer ===\n")
    
    # Test compute_stats
    print("Testing compute_stats...")
    stats_result = analytics_mcp_server.compute_stats(sample_data, "value")
    print(f"Success: {stats_result['success']}")
    if stats_result['success']:
        print(f"Overall count: {stats_result['result']['overall']['count']}")
        print(f"Mean: {stats_result['result']['overall']['mean']}")
    else:
        print(f"Error: {stats_result['error']}")
    
    # Test compute_stats with group_by
    print("\nTesting compute_stats with group_by...")
    grouped_stats_result = analytics_mcp_server.compute_stats(sample_data, "value", "category")
    print(f"Success: {grouped_stats_result['success']}")
    if grouped_stats_result['success']:
        print(f"Groups: {list(grouped_stats_result['result']['groups'].keys())}")
    else:
        print(f"Error: {grouped_stats_result['error']}")
    
    # Test compute_trend
    print("\nTesting compute_trend...")
    trend_result = analytics_mcp_server.compute_trend(sample_data, "date", "value")
    print(f"Success: {trend_result['success']}")
    if trend_result['success']:
        print(f"Direction: {trend_result['result']['direction']}")
        print(f"Slope: {trend_result['result']['slope_per_period']}")
    else:
        print(f"Error: {trend_result['error']}")
    
    # Test compute_forecast
    print("\nTesting compute_forecast...")
    forecast_result = analytics_mcp_server.compute_forecast(sample_data, "date", "value", 2)
    print(f"Success: {forecast_result['success']}")
    if forecast_result['success']:
        print(f"Confidence: {forecast_result['result']['confidence']}")
        print(f"Forecast periods: {len(forecast_result['result']['forecast'])}")
    else:
        print(f"Error: {forecast_result['error']}")
    
    # Test detect_outliers with IQR method
    print("\nTesting detect_outliers (IQR)...")
    outliers_iqr_result = analytics_mcp_server.detect_outliers(sample_data, "value", "iqr")
    print(f"Success: {outliers_iqr_result['success']}")
    if outliers_iqr_result['success']:
        print(f"Outlier count: {outliers_iqr_result['result']['outlier_count']}")
        if outliers_iqr_result['result']['outliers']:
            print(f"First outlier: {outliers_iqr_result['result']['outliers'][0]}")
    else:
        print(f"Error: {outliers_iqr_result['error']}")
    
    # Test detect_outliers with Z-score method
    print("\nTesting detect_outliers (Z-score)...")
    outliers_zscore_result = analytics_mcp_server.detect_outliers(sample_data, "value", "zscore")
    print(f"Success: {outliers_zscore_result['success']}")
    if outliers_zscore_result['success']:
        print(f"Outlier count: {outliers_zscore_result['result']['outlier_count']}")
        if outliers_zscore_result['result']['outliers']:
            print(f"First outlier: {outliers_zscore_result['result']['outliers'][0]}")
    else:
        print(f"Error: {outliers_zscore_result['error']}")
    
    # Test generate_chart
    print("\nTesting generate_chart...")
    chart_result = analytics_mcp_server.generate_chart(
        sample_data, "line", "date", "value", "Value Over Time", "category"
    )
    print(f"Success: {chart_result['success']}")
    if chart_result['success']:
        print(f"Chart type: {chart_result['result']['chart_type']}")
        print(f"Title: {chart_result['result']['title']}")
        print(f"Has plotly config: {'data' in chart_result['result']['plotly']}")
    else:
        print(f"Error: {chart_result['error']}")
    
    print("\n=== All tests completed ===")


if __name__ == "__main__":
    test_analytics_mcp_server()