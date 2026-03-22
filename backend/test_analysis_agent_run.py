"""
Simple test script to verify that the Analysis Agent can run successfully.
This script initializes the Analysis Agent and runs a simple query.

Usage:
    python3 -m backend.test_analysis_agent_run
"""

import sys
import json
from agents.analysis_agent import AnalysisAgent
from observability.logging import get_logger, RequestContext

# Initialize logger
logger = get_logger(__name__)

def main():
    """Run a simple test of the Analysis Agent"""
    # Set a request ID for logging
    RequestContext.set_request_id("test-analysis-agent-run")
    
    print("Initializing Analysis Agent...")
    agent = AnalysisAgent()
    
    # Test query
    query = "What is the average order amount?"
    print(f"\nRunning query: '{query}'")
    
    try:
        result = agent.run(query)
        
        print("\nResult:")
        print(f"Success: {result['success']}")
        
        if result['success']:
            print("\nOutput:")
            print(result['output'])
            
            if result.get('analysis_data'):
                print("\nAnalysis Data:")
                print(json.dumps(result['analysis_data'], indent=2))
            
            if result.get('chart_config'):
                print("\nChart Config:")
                print(json.dumps(result['chart_config'], indent=2))
            
            print("\nAgent ran successfully!")
            return 0
        else:
            print(f"\nError: {result.get('error', 'Unknown error')}")
            return 1
    
    except Exception as e:
        print(f"\nException occurred: {str(e)}")
        return 1

if __name__ == "__main__":
    sys.exit(main())