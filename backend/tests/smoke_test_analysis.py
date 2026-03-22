"""
Smoke Tests for Analysis Agent

This script contains smoke tests for the analysis agent functionality.
It makes requests to the API endpoints and verifies the responses.

Usage:
    python smoke_test_analysis.py

The tests will run against a locally running instance of the API.
Make sure the API is running on http://localhost:8000 before running these tests.
"""

import requests
import json
import time
import sys
from typing import Dict, Any, List, Optional

# API endpoint URLs
BASE_URL = "http://localhost:8000"
QUERY_ENDPOINT = f"{BASE_URL}/query"
ANALYZE_ENDPOINT = f"{BASE_URL}/analyze"
SCHEMA_ENDPOINT = f"{BASE_URL}/schema"

# Test queries
SQL_QUERIES = [
    "List all customers",
    "Show me the orders from January 2025",
    "How many orders do we have?",
]

ANALYTICS_QUERIES = [
    "What is the trend in monthly revenue?",
    "Show me the distribution of order amounts",
    "Find outliers in order values",
    "What is the average order value by customer segment?",
    "Generate a chart of monthly sales"
]

# ANSI color codes for terminal output
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BLUE = "\033[94m"
RESET = "\033[0m"
BOLD = "\033[1m"

def print_header(text: str) -> None:
    """Print a formatted header."""
    print(f"\n{BOLD}{BLUE}{'=' * 80}{RESET}")
    print(f"{BOLD}{BLUE}{text.center(80)}{RESET}")
    print(f"{BOLD}{BLUE}{'=' * 80}{RESET}\n")

def print_success(text: str) -> None:
    """Print a success message."""
    print(f"{GREEN}✓ {text}{RESET}")

def print_warning(text: str) -> None:
    """Print a warning message."""
    print(f"{YELLOW}⚠ {text}{RESET}")

def print_error(text: str) -> None:
    """Print an error message."""
    print(f"{RED}✗ {text}{RESET}")

def print_info(text: str) -> None:
    """Print an info message."""
    print(f"{BLUE}ℹ {text}{RESET}")

def make_request(endpoint: str, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Make a request to the API endpoint."""
    payload = {"query": query}
    if context:
        payload["context"] = context
    
    try:
        response = requests.post(endpoint, json=payload)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print_error(f"Request failed: {str(e)}")
        if hasattr(e, 'response') and e.response is not None:
            try:
                error_data = e.response.json()
                print_error(f"Error response: {json.dumps(error_data, indent=2)}")
            except:
                print_error(f"Error status code: {e.response.status_code}")
                print_error(f"Error text: {e.response.text}")
        return {"success": False, "error": str(e)}

def check_schema() -> bool:
    """Check if the schema endpoint is working."""
    print_info("Checking schema endpoint...")
    try:
        response = requests.get(SCHEMA_ENDPOINT)
        response.raise_for_status()
        schema = response.json()
        
        if schema.get("success") and schema.get("schema"):
            tables = list(schema["schema"].keys())
            print_success(f"Schema endpoint working. Found tables: {', '.join(tables)}")
            return True
        else:
            print_error("Schema endpoint returned unexpected format")
            return False
    except requests.exceptions.RequestException as e:
        print_error(f"Schema endpoint check failed: {str(e)}")
        return False

def test_query_endpoint(query: str) -> Dict[str, Any]:
    """Test the /query endpoint with a specific query."""
    print_info(f"Testing /query endpoint with: '{query}'")
    start_time = time.time()
    result = make_request(QUERY_ENDPOINT, query)
    elapsed_time = time.time() - start_time
    
    if result.get("success"):
        print_success(f"Query successful (took {elapsed_time:.2f}s)")
        
        # Check if the response contains a widget
        answer = result.get("answer", {})
        if isinstance(answer, dict) and "type" in answer:
            widget_type = answer.get("type")
            print_success(f"Response contains a {widget_type} widget")
            
            # Check for chart widget
            if widget_type == "chart":
                if "data" in answer and isinstance(answer["data"], dict):
                    print_success("Chart data is present")
                else:
                    print_warning("Chart widget missing data")
            
            # Check for table widget
            elif widget_type == "table":
                if "data" in answer and "rows" in answer["data"]:
                    row_count = len(answer["data"]["rows"])
                    print_success(f"Table widget contains {row_count} rows")
                else:
                    print_warning("Table widget missing rows data")
        else:
            print_warning("Response does not contain a structured widget")
    else:
        print_error(f"Query failed: {result.get('error', 'Unknown error')}")
    
    return result

def test_analyze_endpoint(query: str) -> Dict[str, Any]:
    """Test the /analyze endpoint with a specific query."""
    print_info(f"Testing /analyze endpoint with: '{query}'")
    start_time = time.time()
    result = make_request(ANALYZE_ENDPOINT, query)
    elapsed_time = time.time() - start_time
    
    if result.get("success"):
        print_success(f"Analysis successful (took {elapsed_time:.2f}s)")
        
        # Check for chart_config
        if "chart_config" in result and result["chart_config"]:
            print_success("Chart configuration is present")
            
            # Check chart structure
            chart_config = result["chart_config"]
            if "chart_type" in chart_config and "plotly" in chart_config:
                print_success(f"Chart type: {chart_config['chart_type']}")
            else:
                print_warning("Chart configuration missing required fields")
        else:
            print_warning("No chart configuration in response")
            
        # Check for analysis_metadata
        if "analysis_metadata" in result and result["analysis_metadata"]:
            print_success("Analysis metadata is present")
        else:
            print_warning("No analysis metadata in response")
    else:
        print_error(f"Analysis failed: {result.get('error', 'Unknown error')}")
    
    return result

def run_smoke_tests() -> None:
    """Run all smoke tests."""
    print_header("ANALYSIS AGENT SMOKE TESTS")
    
    # Check if the API is running
    try:
        response = requests.get(BASE_URL)
        print_success("API is running")
    except requests.exceptions.ConnectionError:
        print_error(f"Cannot connect to API at {BASE_URL}")
        print_error("Make sure the API is running before running smoke tests")
        sys.exit(1)
    
    # Check schema
    schema_ok = check_schema()
    if not schema_ok:
        print_warning("Schema check failed, but continuing with tests")
    
    # Test SQL queries
    print_header("TESTING SQL QUERIES")
    for query in SQL_QUERIES:
        test_query_endpoint(query)
        print()
    
    # Test analytics queries
    print_header("TESTING ANALYTICS QUERIES")
    for query in ANALYTICS_QUERIES:
        test_query_endpoint(query)
        print()
    
    # Test analyze endpoint
    print_header("TESTING /analyze ENDPOINT")
    for query in ANALYTICS_QUERIES:
        test_analyze_endpoint(query)
        print()
    
    # Test error handling
    print_header("TESTING ERROR HANDLING")
    
    # Test invalid SQL query
    print_info("Testing invalid SQL query")
    result = test_query_endpoint("SELECT * FROM nonexistent_table")
    if not result.get("success"):
        print_success("Error handling for invalid SQL query works correctly")
    else:
        print_error("Error handling for invalid SQL query failed")
    
    # Test empty query
    print_info("Testing empty query")
    result = test_query_endpoint("")
    if not result.get("success"):
        print_success("Error handling for empty query works correctly")
    else:
        print_error("Error handling for empty query failed")
    
    print_header("SMOKE TESTS COMPLETED")

if __name__ == "__main__":
    run_smoke_tests()