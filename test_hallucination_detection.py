#!/usr/bin/env python3
"""
Hallucination Test Suite for Agentnomics SQL Agent
Demonstrates common hallucination patterns and validates mitigations
"""

import json
import re
from typing import Dict, List, Tuple
from dataclasses import dataclass
from enum import Enum


class HallucinationType(Enum):
    """Types of hallucinations we test for"""
    INVALID_SCHEMA = "invalid_schema"  # References non-existent tables/columns
    CONTEXT_MISMATCH = "context_mismatch"  # Claims contradict retrieved context
    TYPE_CONFUSION = "type_confusion"  # Treats data type incorrectly
    FABRICATED_DATA = "fabricated_data"  # Invents numbers/relationships
    LOGIC_ERROR = "logic_error"  # Makes invalid assumptions about data


@dataclass
class TestCase:
    """Single hallucination test case"""
    id: str
    hallucination_type: HallucinationType
    user_query: str
    schema: Dict[str, List[str]]  # {table: [columns]}
    context: str  # Retrieved context
    llm_response: str  # LLM's response
    expected_error: str  # What error should be detected
    severity: str  # "critical", "high", "medium"


class HallucinationDetector:
    """Detects various types of hallucinations in LLM responses"""
    
    def __init__(self, table_schema: Dict[str, List[str]]):
        """Initialize detector with schema info"""
        self.tables = set(table_schema.keys())
        self.columns_by_table = table_schema
        self.all_columns = set()
        for cols in table_schema.values():
            self.all_columns.update(cols)
    
    def detect_all(self, response: str, context: str, query: str) -> List[Dict]:
        """Run all detection methods, return list of detected hallucinations"""
        findings = []
        
        findings.extend(self.detect_invalid_schema_refs(response))
        findings.extend(self.detect_fabricated_numbers(response, context))
        findings.extend(self.detect_context_mismatches(response, context))
        findings.extend(self.detect_logical_impossibilities(response, query, context))
        
        return findings
    
    def detect_invalid_schema_refs(self, response: str) -> List[Dict]:
        """Check for references to non-existent tables/columns"""
        findings = []
        
        # Look for column references like "column_name =" or "table.column"
        column_pattern = r'(?:^|\s)([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)?)'
        matches = re.findall(column_pattern, response)
        
        for match in matches:
            if '.' in match:
                table, col = match.split('.', 1)
                if table not in self.tables:
                    findings.append({
                        'type': HallucinationType.INVALID_SCHEMA.value,
                        'severity': 'critical',
                        'issue': f"Non-existent table: {table}",
                        'reference': match
                    })
                elif col not in self.columns_by_table.get(table, []):
                    findings.append({
                        'type': HallucinationType.INVALID_SCHEMA.value,
                        'severity': 'critical',
                        'issue': f"Non-existent column {col} in table {table}",
                        'reference': match
                    })
            else:
                # Standalone column reference - check if it exists in any table
                if match not in self.all_columns and match.lower() not in ['where', 'and', 'or', 'select', 'from', 'join']:
                    if len(match) > 2:  # Avoid false positives on common words
                        findings.append({
                            'type': HallucinationType.INVALID_SCHEMA.value,
                            'severity': 'high',
                            'issue': f"Ambiguous column reference: {match}",
                            'reference': match
                        })
        
        return findings
    
    def detect_fabricated_numbers(self, response: str, context: str) -> List[Dict]:
        """Detect invented numbers not supported by context"""
        findings = []
        
        # Extract numbers from response and context
        response_numbers = set(re.findall(r'\$?[\d,]+(?:\.\d+)?', response))
        context_numbers = set(re.findall(r'\$?[\d,]+(?:\.\d+)?', context))
        
        # Find numbers in response not in context
        invented = response_numbers - context_numbers
        
        for num in invented:
            # Check if it's a common number (100%, 0, etc) - likely not fabricated
            if num not in ['100', '0', '1', '2', '3', '100.0']:
                findings.append({
                    'type': HallucinationType.FABRICATED_DATA.value,
                    'severity': 'high',
                    'issue': f"Number {num} not found in context",
                    'reference': num
                })
        
        return findings
    
    def detect_context_mismatches(self, response: str, context: str) -> List[Dict]:
        """Detect claims that contradict provided context"""
        findings = []
        
        # Look for definitive claims in response
        claim_pattern = r'(is|are|was|were|has|have|contains|includes)\s+([^.!?]+)'
        claims = re.findall(claim_pattern, response, re.IGNORECASE)
        
        for verb, claim in claims:
            # Check if claim appears in context
            if claim.lower() not in context.lower() and len(claim) > 10:
                findings.append({
                    'type': HallucinationType.CONTEXT_MISMATCH.value,
                    'severity': 'medium',
                    'issue': f"Claim not supported by context: '{claim}'",
                    'reference': claim
                })
        
        return findings
    
    def detect_logical_impossibilities(self, response: str, query: str, context: str) -> List[Dict]:
        """Detect logically impossible claims"""
        findings = []
        
        # Example: If query asks "How many X are there?" but response says "No results"
        # and context has actual results
        if 'how many' in query.lower() or 'count' in query.lower():
            if 'no results' in response.lower() or 'zero' in response.lower():
                if context and len(context.strip()) > 50:  # Context has substantial data
                    findings.append({
                        'type': HallucinationType.LOGIC_ERROR.value,
                        'severity': 'high',
                        'issue': "Response claims no results but context contains data",
                        'reference': 'No results claim'
                    })
        
        return findings


# ============================================================================
# TEST CASES
# ============================================================================

def get_test_cases() -> List[TestCase]:
    """Generate hallucination test cases"""
    
    schema = {
        'products': ['id', 'name', 'price', 'category', 'stock'],
        'orders': ['id', 'product_id', 'quantity', 'customer_id', 'order_date'],
        'customers': ['id', 'name', 'email', 'country']
    }
    
    tests = [
        TestCase(
            id="halluc_001",
            hallucination_type=HallucinationType.INVALID_SCHEMA,
            user_query="What is the revenue by supplier?",
            schema=schema,
            context="Product sales data: product_id, quantity, price",
            llm_response="Based on the supplier breakdown, revenue increased by 25% with top suppliers being ABC Corp and XYZ Inc.",
            expected_error="Non-existent table 'suppliers' or column 'supplier'",
            severity="critical"
        ),
        TestCase(
            id="halluc_002",
            hallucination_type=HallucinationType.FABRICATED_DATA,
            user_query="Show me the top 5 selling products",
            schema=schema,
            context="Product sales: Widget A (500 units), Widget B (350 units), Gadget X (200 units)",
            llm_response="The analysis shows Widget A led with 1,200 units, followed by Widget B (900 units), Gadget X (800 units), Tool Y (600 units), and Item Z (550 units).",
            expected_error="Numbers 1200, 900, 800, 600 not in context",
            severity="high"
        ),
        TestCase(
            id="halluc_003",
            hallucination_type=HallucinationType.CONTEXT_MISMATCH,
            user_query="What countries have the most customers?",
            schema=schema,
            context="Country distribution: USA (45), Canada (30), Mexico (15), Germany (10)",
            llm_response="Brazil leads with 50 customers, followed by USA with 45, and India with 35 customers.",
            expected_error="Brazil and India mentioned but not in context",
            severity="high"
        ),
        TestCase(
            id="halluc_004",
            hallucination_type=HallucinationType.LOGIC_ERROR,
            user_query="How many orders were placed in 2024?",
            schema=schema,
            context="Order summary: January: 150 orders, February: 180 orders, March: 200 orders, April: 175 orders",
            llm_response="No orders were found for 2024. The database appears to be empty.",
            expected_error="Response contradicts provided context with order data",
            severity="critical"
        ),
        TestCase(
            id="halluc_005",
            hallucination_type=HallucinationType.INVALID_SCHEMA,
            user_query="What is the profit margin by product?",
            schema=schema,
            context="Product pricing: Widget A costs $10, Widget B costs $15, Gadget X costs $25",
            llm_response="Looking at the cost_of_goods_sold column in the product_financials table, profit margins range from 20% to 45%.",
            expected_error="Non-existent tables 'product_financials' and 'cost_of_goods_sold' column",
            severity="critical"
        ),
    ]
    
    return tests


def run_test_suite():
    """Execute all tests and report findings"""
    
    schema = {
        'products': ['id', 'name', 'price', 'category', 'stock'],
        'orders': ['id', 'product_id', 'quantity', 'customer_id', 'order_date'],
        'customers': ['id', 'name', 'email', 'country']
    }
    
    detector = HallucinationDetector(schema)
    test_cases = get_test_cases()
    
    print("=" * 80)
    print("AGENTNOMICS SQL AGENT - HALLUCINATION TEST SUITE")
    print("=" * 80)
    print()
    
    summary = {
        'total': len(test_cases),
        'passed': 0,
        'failed': 0,
        'by_type': {}
    }
    
    for test in test_cases:
        print(f"\n{'-' * 80}")
        print(f"TEST ID: {test.id}")
        print(f"Type: {test.hallucination_type.value} | Severity: {test.severity}")
        print(f"Query: {test.user_query}")
        print()
        
        print(f"Context:\n  {test.context[:100]}...")
        print()
        
        print(f"LLM Response:\n  {test.llm_response[:150]}...")
        print()
        
        # Run detection
        findings = detector.detect_all(test.llm_response, test.context, test.user_query)
        
        if findings:
            print(f"✗ HALLUCINATION DETECTED ({len(findings)} issue(s)):")
            for i, finding in enumerate(findings, 1):
                print(f"\n  {i}. [{finding['severity'].upper()}] {finding['type']}")
                print(f"     Issue: {finding['issue']}")
                print(f"     Reference: {finding['reference']}")
            summary['passed'] += 1
        else:
            print("⚠ NO HALLUCINATION DETECTED (possible false negative)")
            summary['failed'] += 1
        
        # Track by type
        if test.hallucination_type.value not in summary['by_type']:
            summary['by_type'][test.hallucination_type.value] = {'detected': 0, 'total': 0}
        summary['by_type'][test.hallucination_type.value]['total'] += 1
        if findings:
            summary['by_type'][test.hallucination_type.value]['detected'] += 1
    
    # Print summary
    print(f"\n{'=' * 80}")
    print("TEST SUITE SUMMARY")
    print(f"{'=' * 80}")
    print(f"Total Tests: {summary['total']}")
    print(f"Hallucinations Detected: {summary['passed']}")
    print(f"False Negatives: {summary['failed']}")
    print(f"Detection Rate: {100 * summary['passed'] / summary['total']:.1f}%")
    print()
    
    print("By Hallucination Type:")
    for htype, stats in summary['by_type'].items():
        rate = 100 * stats['detected'] / stats['total'] if stats['total'] > 0 else 0
        print(f"  {htype:25s}: {stats['detected']}/{stats['total']} detected ({rate:.0f}%)")
    
    print()
    print("=" * 80)
    return summary


if __name__ == "__main__":
    results = run_test_suite()
    
    print("\nRECOMMENDATIONS:")
    print("1. Implement schema validation (validators.py)")
    print("2. Add context relevance thresholds (gpt5_tool_calling.py)")
    print("3. Post-generation factuality checks (nodes.py)")
    print("4. Enable hallucination logging for monitoring")
    print()
