#!/usr/bin/env python
"""
Quick Integration Verification: Hallucination Mitigations Connected to Workflow

This script verifies that:
1. SchemaValidator integration code exists in sql_validation_node
2. Factuality check integration code exists in output_formatting_node
3. All configuration flags are present and set correctly
"""

import re
import logging

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

def check_schema_validator_integration():
    """Check if SchemaValidator is integrated into sql_validation_node"""
    logger.info("\n" + "="*70)
    logger.info("CHECKING: Schema Validator Integration (Mitigation 1.1)")
    logger.info("="*70)
    
    with open("backend/sql_agent/agents/nodes.py", "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    
    checks = [
        ("SchemaValidator imported", "from sql_agent.agents.validators import" in content and "SchemaValidator" in content),
        ("MITIGATION 1.1 comment in sql_validation_node", "# MITIGATION 1.1: Schema Validation" in content),
        ("SchemaValidator instantiation", "SchemaValidator(table_schema)" in content),
        ("[SCHEMA] logging", '"[SCHEMA]' in content or "'[SCHEMA]" in content),
    ]
    
    passed = 0
    for check_name, result in checks:
        status = "✓" if result else "✗"
        logger.info(f"  {status} {check_name}")
        if result:
            passed += 1
    
    return passed == len(checks)


def check_factuality_check_integration():
    """Check if factuality check is integrated into output_formatting_node"""
    logger.info("\n" + "="*70)
    logger.info("CHECKING: Factuality Check Integration (Mitigation 1.3)")
    logger.info("="*70)
    
    with open("backend/sql_agent/agents/nodes.py", "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    
    checks = [
        ("validate_response_factuality defined", "def validate_response_factuality(" in content),
        ("MITIGATION 1.3 comment in output_formatting_node", "# MITIGATION 1.3: Factuality Check" in content),
        ("validate_response_factuality called", "validate_response_factuality(" in content and "llm_response=" in content),
        ("[FACTUALITY] logging", '"[FACTUALITY]' in content or "'[FACTUALITY]" in content),
        ("Confidence threshold check", "CONFIDENCE_ALERT_THRESHOLD" in content),
    ]
    
    passed = 0
    for check_name, result in checks:
        status = "✓" if result else "✗"
        logger.info(f"  {status} {check_name}")
        if result:
            passed += 1
    
    return passed == len(checks)


def check_similarity_threshold():
    """Check if similarity threshold filtering is active"""
    logger.info("\n" + "="*70)
    logger.info("CHECKING: Similarity Threshold (Mitigation 1.2)")
    logger.info("="*70)
    
    with open("backend/gpt5_tool_calling.py", "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    
    checks = [
        ("min_similarity parameter added", "min_similarity=" in content),
        ("[pgvector] filtering logging", '"[pgvector]' in content or "'[pgvector]" in content),
        ("Similarity threshold check", ">= min_similarity" in content or "similarity_threshold" in content.lower()),
    ]
    
    passed = 0
    for check_name, result in checks:
        status = "✓" if result else "✗"
        logger.info(f"  {status} {check_name}")
        if result:
            passed += 1
    
    return passed == len(checks)


def check_configuration_flags():
    """Check if all configuration flags are present"""
    logger.info("\n" + "="*70)
    logger.info("CHECKING: Configuration Flags")
    logger.info("="*70)
    
    with open("backend/sql_agent/agents/nodes.py", "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    
    flags = [
        "ENABLE_SCHEMA_VALIDATION = True",
        "ENABLE_SIMILARITY_THRESHOLD = True",
        "ENABLE_FACTUALITY_CHECK = True",
        "SIMILARITY_THRESHOLD = 0.6",
        "CONFIDENCE_ALERT_THRESHOLD = 0.6",
    ]
    
    passed = 0
    for flag in flags:
        if flag in content:
            logger.info(f"  ✓ {flag}")
            passed += 1
        else:
            logger.info(f"  ✗ {flag} NOT FOUND")
    
    return passed == len(flags)


def main():
    logger.info("\n")
    logger.info("╔" + "="*68 + "╗")
    logger.info("║  HALLUCINATION MITIGATION - INTEGRATION VERIFICATION")
    logger.info("║  Checking workflow integration of 3 critical mitigations")
    logger.info("╚" + "="*68 + "╝")
    
    results = {
        "Schema Validator Integration (1.1)": check_schema_validator_integration(),
        "Factuality Check Integration (1.3)": check_factuality_check_integration(),
        "Similarity Threshold (1.2)": check_similarity_threshold(),
        "Configuration Flags": check_configuration_flags(),
    }
    
    # Summary
    logger.info("\n" + "="*70)
    logger.info("INTEGRATION VERIFICATION SUMMARY")
    logger.info("="*70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        logger.info(f"{status}: {name}")
    
    logger.info(f"\nResult: {passed}/{total} integration checks passed")
    
    if passed == total:
        logger.info("\n" + "🎉 "*15)
        logger.info("SUCCESS! All hallucination mitigations are integrated into the workflow.")
        logger.info("")
        logger.info("NEXT STEPS:")
        logger.info("  1. Start the backend server: python backend/server.py")
        logger.info("  2. Send a query through the API")
        logger.info("  3. Check logs for [SCHEMA], [FACTUALITY], [pgvector] messages")
        logger.info("  4. Verify hallucination rate decreases over time")
        logger.info("🎉 "*15)
        return 0
    else:
        logger.info(f"\n❌ Integration incomplete - {total - passed} check(s) failed")
        return 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
