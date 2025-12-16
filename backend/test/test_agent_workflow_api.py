#!/usr/bin/env python3
"""
Test script for new agent-specific workflow API endpoints
"""
import requests
import json

BASE_URL = "http://localhost:5001/api/workflows"

def test_get_agent_workflows():
    """Test GET /api/workflows/agents/<agent_id>/workflows"""
    print("\n" + "="*60)
    print("TEST 1: Get workflows for agent")
    print("="*60)

    agent_id = 1  # Test with first agent
    url = f"{BASE_URL}/agents/{agent_id}/workflows"

    response = requests.get(url)
    print(f"Status: {response.status_code}")

    if response.status_code == 200:
        workflows = response.json()
        print(f"✅ Found {len(workflows)} workflows for agent {agent_id}")
        if workflows:
            print(f"   Example: {workflows[0]['name']}")
    else:
        print(f"❌ Error: {response.json()}")

    return response.status_code == 200


def test_get_agent_documents():
    """Test GET /api/workflows/agents/<agent_id>/documents"""
    print("\n" + "="*60)
    print("TEST 2: Get documents for agent")
    print("="*60)

    agent_id = 1
    url = f"{BASE_URL}/agents/{agent_id}/documents"

    response = requests.get(url)
    print(f"Status: {response.status_code}")

    if response.status_code == 200:
        data = response.json()
        agent = data.get('agent', {})
        documents = data.get('documents', [])
        print(f"✅ Agent: {agent.get('label')}")
        print(f"✅ Found {len(documents)} documents")
        if documents:
            print(f"   Example document: {documents[0]['title']}")
    else:
        print(f"❌ Error: {response.json()}")

    return response.status_code == 200


def test_get_agent_dashboard_tiles():
    """Test GET /api/workflows/agents/<agent_id>/dashboard-tiles"""
    print("\n" + "="*60)
    print("TEST 3: Get dashboard tiles for agent")
    print("="*60)

    agent_id = 1
    url = f"{BASE_URL}/agents/{agent_id}/dashboard-tiles"

    response = requests.get(url)
    print(f"Status: {response.status_code}")

    if response.status_code == 200:
        tiles = response.json()
        print(f"✅ Found {len(tiles)} dashboard tiles for agent {agent_id}")
        if tiles:
            print(f"   Example tile: {tiles[0]['Name']}")
    else:
        print(f"❌ Error: {response.json()}")

    return response.status_code == 200


def test_create_agent_workflow():
    """Test POST /api/workflows/agents/<agent_id>/workflows"""
    print("\n" + "="*60)
    print("TEST 4: Create workflow for agent")
    print("="*60)

    agent_id = 1
    url = f"{BASE_URL}/agents/{agent_id}/workflows"

    payload = {
        "name": "Test Agent Workflow",
        "description": "Automated test workflow",
        "created_by": "test_script"
    }

    response = requests.post(url, json=payload)
    print(f"Status: {response.status_code}")

    if response.status_code == 201:
        data = response.json()
        workflow = data.get('workflow', {})
        print(f"✅ Created workflow: {workflow.get('name')}")
        print(f"   Workflow ID: {workflow.get('id')}")
        print(f"   Agent ID: {workflow.get('agent_id')}")
        print(f"   Agent Label: {workflow.get('agent_label')}")

        # Verify agent block is prepopulated
        schema = workflow.get('schema_definition', {})
        visual_layout = schema.get('visual_layout', {})
        nodes = visual_layout.get('nodes', [])

        if nodes and nodes[0]['type'] == 'agent':
            agent_block = nodes[0]
            print(f"✅ Agent block prepopulated:")
            print(f"   - Type: {agent_block['type']}")
            print(f"   - Locked: {agent_block.get('locked')}")
            print(f"   - Documents: {len(agent_block['data'].get('documents', []))}")
            print(f"   - Retrieval mode: {agent_block['data']['config'].get('retrieval_mode')}")
        else:
            print(f"❌ Agent block not found in workflow")

        # Return workflow ID for cleanup
        return workflow.get('id')
    else:
        print(f"❌ Error: {response.json()}")
        return None


def test_invalid_agent():
    """Test with invalid agent ID"""
    print("\n" + "="*60)
    print("TEST 5: Test with invalid agent ID")
    print("="*60)

    agent_id = 99999  # Non-existent agent
    url = f"{BASE_URL}/agents/{agent_id}/workflows"

    response = requests.get(url)
    print(f"Status: {response.status_code}")

    if response.status_code == 404:
        print(f"✅ Correctly returned 404 for invalid agent")
    else:
        print(f"❌ Expected 404, got {response.status_code}")

    return response.status_code == 404


def cleanup_test_workflow(workflow_id):
    """Delete the test workflow"""
    if not workflow_id:
        return

    print("\n" + "="*60)
    print("CLEANUP: Deleting test workflow")
    print("="*60)

    url = f"http://localhost:5001/api/workflows/{workflow_id}"
    response = requests.delete(url)

    if response.status_code == 200:
        print(f"✅ Test workflow {workflow_id} deleted")
    else:
        print(f"⚠️  Could not delete workflow {workflow_id}: {response.status_code}")


def main():
    print("\n🚀 Starting API Endpoint Tests")
    print("="*60)

    try:
        # Check if server is running
        response = requests.get(BASE_URL)
        if response.status_code != 200:
            print("❌ Server not responding. Make sure backend is running!")
            return
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to backend. Make sure server is running on http://localhost:5001")
        return

    # Run tests
    results = []
    results.append(("Get Agent Workflows", test_get_agent_workflows()))
    results.append(("Get Agent Documents", test_get_agent_documents()))
    results.append(("Get Agent Dashboard Tiles", test_get_agent_dashboard_tiles()))

    workflow_id = test_create_agent_workflow()
    results.append(("Create Agent Workflow", workflow_id is not None))

    results.append(("Invalid Agent ID", test_invalid_agent()))

    # Cleanup
    if workflow_id:
        cleanup_test_workflow(workflow_id)

    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)

    for test_name, passed in results:
        status = "✅ PASSED" if passed else "❌ FAILED"
        print(f"{status}: {test_name}")

    total_tests = len(results)
    passed_tests = sum(1 for _, passed in results if passed)

    print(f"\nTotal: {passed_tests}/{total_tests} tests passed")

    if passed_tests == total_tests:
        print("\n✅✅✅ ALL TESTS PASSED! ✅✅✅")
        return 0
    else:
        print(f"\n❌ {total_tests - passed_tests} test(s) failed")
        return 1


if __name__ == '__main__':
    import sys
    sys.exit(main())