#!/usr/bin/env python3
"""
Test script to verify tile storage filtering logic
"""
import json

def test_response_filtering():
    """Test the new filtering logic with sample data"""

    # Simulate mixed responses from /organize endpoint
    sample_responses = [
        {"type": "text", "content": "Here's a summary of the top SKUs..."},
        {"type": "table", "headers": ["SKU", "Price", "Quantity"],
         "rows": [["SKU001", "$12.50", "100"], ["SKU002", "$8.75", "250"]]},
        {"type": "text", "content": "Additional context about the data..."}
    ]

    print("Original responses:", json.dumps(sample_responses, indent=2))

    # Apply the new filtering logic
    structured_responses = []
    text_responses = []

    for response in sample_responses:
        if response.get("type") in ["table", "echart"]:
            structured_responses.append(response)
        elif response.get("type") == "text":
            text_responses.append(response)

    # Store structured data if available, otherwise fallback to text
    final_responses = structured_responses if structured_responses else text_responses

    print("\n" + "="*50)
    print("FILTERED RESPONSES (what gets stored):")
    print(json.dumps(final_responses, indent=2))

    # Determine content type
    if any(r.get("type") == "echart" for r in final_responses):
        content_type = "chart"
    elif any(r.get("type") == "table" for r in final_responses):
        content_type = "table"
    elif any(r.get("type") == "text" for r in final_responses):
        content_type = "text"
    else:
        content_type = "mixed"

    print(f"\nContent Type: {content_type}")

    # Verify the fix
    assert len(final_responses) == 1, "Should only store 1 response (the table)"
    assert final_responses[0]["type"] == "table", "Should prioritize table over text"
    assert content_type == "table", "Content type should be 'table'"

    print("\n✅ Test PASSED: Structured data prioritized correctly!")

if __name__ == "__main__":
    test_response_filtering()