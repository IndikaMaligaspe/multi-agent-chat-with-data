"""
Test script to verify that the workflow correctly routes requests.

This script tests:
1. SQL query routing and execution
2. Analytics query routing and execution
"""

import sys
import json
import time
from observability.logging import get_logger, log_with_props, RequestContext
from graph.workflow import create_workflow

# Initialize logger
logger = get_logger(__name__)

def test_workflow(query, expected_intent):
    """
    Test the workflow with a specific query and expected intent.
    
    Args:
        query: The query to test
        expected_intent: The expected intent ('sql' or 'analytics')
    
    Returns:
        True if the test passes, False otherwise
    """
    # Set a request ID for logging
    request_id = f"test-workflow-{expected_intent}-{int(time.time())}"
    RequestContext.set_request_id(request_id)
    
    print(f"\n\n{'='*80}")
    print(f"Testing query: '{query}'")
    print(f"Expected intent: {expected_intent}")
    print(f"{'='*80}\n")
    
    # Create the workflow
    workflow = create_workflow()
    
    # Initial state
    initial_state = {
        "query": query,
        "intent": "",  # Will be set by query_router
        "sql_result": [],
        "analysis_result": [],
        "validation_result": [],
        "errors": [],
        "feedback_score": 0,
        "feedback_message": "",
        "feedback_attempt": 0,
        "feedback_exceeded": False
    }
    
    try:
        # Run the workflow
        print("Running workflow...")
        result = workflow.invoke(initial_state)
        
        # Check the result
        print("\nWorkflow execution completed.")
        
        # Check if the intent was set correctly
        actual_intent = result.get('intent', '')
        intent_match = actual_intent == expected_intent
        print(f"Intent check: {'✅ PASS' if intent_match else '❌ FAIL'}")
        print(f"  Expected: {expected_intent}")
        print(f"  Actual: {actual_intent}")
        
        # Check if the appropriate result field was populated
        if expected_intent == 'sql':
            has_result = bool(result.get('sql_result', []))
            result_field = 'sql_result'
        else:
            has_result = bool(result.get('analysis_result', []))
            result_field = 'analysis_result'
        
        print(f"Result check: {'✅ PASS' if has_result else '❌ FAIL'}")
        print(f"  Expected {result_field} to be populated")
        
        # Check if final_answer was generated
        has_answer = 'final_answer' in result and result['final_answer']
        print(f"Answer check: {'✅ PASS' if has_answer else '❌ FAIL'}")
        
        # Print the final answer type
        if has_answer:
            answer_type = result['final_answer'].get('type', 'unknown')
            print(f"  Answer type: {answer_type}")
            
            # For analytics queries, check if chart_config was used
            if expected_intent == 'analytics' and result.get('analysis_result'):
                analysis_result = result['analysis_result'][-1]
                has_chart = bool(analysis_result.get('chart_config'))
                print(f"Chart check: {'✅ PASS' if has_chart else '❌ FAIL (no chart config)'}")
        
        # Overall test result
        test_passed = intent_match and has_result and has_answer
        print(f"\nOverall test result: {'✅ PASS' if test_passed else '❌ FAIL'}")
        
        return test_passed
    
    except Exception as e:
        print(f"\n❌ ERROR: {str(e)}")
        return False

def main():
    """Run tests for both SQL and analytics queries"""
    # Test SQL query
    sql_query = "List all customers from the USA"
    sql_test_passed = test_workflow(sql_query, 'sql')
    
    # Test analytics query
    analytics_query = "What is the trend in monthly revenue?"
    analytics_test_passed = test_workflow(analytics_query, 'analytics')
    
    # Summary
    print("\n\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    print(f"SQL query test: {'✅ PASS' if sql_test_passed else '❌ FAIL'}")
    print(f"Analytics query test: {'✅ PASS' if analytics_test_passed else '❌ FAIL'}")
    
    # Overall result
    all_passed = sql_test_passed and analytics_test_passed
    print(f"\nOverall result: {'✅ ALL TESTS PASSED' if all_passed else '❌ SOME TESTS FAILED'}")
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())