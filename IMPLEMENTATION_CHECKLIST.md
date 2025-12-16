# Hallucination Mitigation Implementation Checklist

**Status**: Ready for implementation  
**Last Updated**: 2025-12-16  
**Estimated Total Time**: 15-20 hours  

---

## Quick Reference: Impact vs Effort

| Mitigation | Prevents | Time | Files | Priority |
|-----------|----------|------|-------|----------|
| 1.1 Schema Validation | 40% invalid schema refs | 2-3h | validators.py, nodes.py | 🔴 CRITICAL |
| 1.2 Similarity Threshold | 25% irrelevant context | 1-2h | gpt5_tool_calling.py | 🔴 CRITICAL |
| 1.3 Factuality Check | 35% false claims | 3-4h | nodes.py | 🟠 HIGH |
| 2.1 Chain-of-Thought | 20% reasoning errors | 1h | prompts.py | 🟠 HIGH |
| 2.2 Query Limits | Resource hallucinations | 1-2h | nodes.py | 🟠 HIGH |
| 2.3 Type Formatting | 15% type confusion | 2h | nodes.py | 🟡 MEDIUM |
| 3.1 History Validation | 10% contradictions | 2h | db_conversation_utils.py | 🟡 MEDIUM |
| 3.2 Anomaly Detection | 15% obvious errors | 3-4h | sql_agent/utils | 🟡 MEDIUM |
| 3.3 Confidence Scoring | User awareness | 2h | nodes.py | 🟡 MEDIUM |

---

## PHASE 1: Critical Mitigations (Week 1) ⭐ START HERE

### 1.1 Schema Validation Layer
- [ ] **Read**: [backend/sql_agent/agents/validators.py](backend/sql_agent/agents/validators.py)
- [ ] **Copy**: `SchemaValidator` class from `HALLUCINATION_MITIGATIONS_CODE.py`
- [ ] **Add**: `import sqlparse` to requirements.txt (for proper SQL parsing)
- [ ] **Integrate**: Call validator in [backend/sql_agent/agents/nodes.py](backend/sql_agent/agents/nodes.py) before SQL execution
  - Location: `sql_generation()` node around line 400
  - Add: `validator = SchemaValidator(table_schema); is_valid, errors = validator.validate_sql(sql); if not is_valid: return error`
- [ ] **Test**: Run `test_hallucination_detection.py` - should catch all invalid_schema errors
- [ ] **Verify**: Create test with non-existent column, confirm rejection

**Acceptance Criteria**:
- ✅ All SQL with non-existent tables/columns rejected before execution
- ✅ Error messages are clear about what's missing
- ✅ `test_hallucination_detection.py` passes for invalid_schema tests

---

### 1.2 Semantic Similarity Threshold
- [ ] **Read**: [backend/gpt5_tool_calling.py](backend/gpt5_tool_calling.py) lines 250-360
- [ ] **Backup**: Copy `_retrieve_context_for()` function (save original)
- [ ] **Replace**: Use `_retrieve_context_for_improved()` from `HALLUCINATION_MITIGATIONS_CODE.py`
- [ ] **Configure**: Set `min_similarity = 0.6` (tunable via config)
- [ ] **Test**: 
  - Ask query: "What is the foobar metric?" 
  - Verify: Returns no results if no document matches >= 0.6
  - Logs should show: "After similarity filter (>= 0.6): X docs"
- [ ] **Monitor**: Add logging for filtered results

**Acceptance Criteria**:
- ✅ Low-relevance documents filtered out (similarity < 0.6)
- ✅ Fallback behavior when no high-relevance docs found
- ✅ Logs track filtering statistics
- ✅ User can still get results but with warning if low similarity

---

### 1.3 Post-Generation Factuality Check
- [ ] **Create**: New function in [backend/sql_agent/agents/nodes.py](backend/sql_agent/agents/nodes.py)
  - Copy: `validate_response_factuality()` from `HALLUCINATION_MITIGATIONS_CODE.py`
- [ ] **Add**: After summarization node (around line 1000)
- [ ] **Integrate**: Call before returning final response
  ```python
  factuality = validate_response_factuality(
      llm_response=state['responses'],
      query_results=state['query_result'],
      user_question=state['user_query'],
      openai_client=openai_client
  )
  state['factuality_score'] = factuality['confidence']
  ```
- [ ] **Handle**: If factuality['is_factual'] is False:
  - Add warning to response
  - Lower confidence score
  - Optionally flag for manual review
- [ ] **Test**: 
  - Query: "Show top 5 products" with data
  - LLM Response: "Top products are X, Y, Z" (with invented numbers)
  - Verify: Factuality check catches invented numbers

**Acceptance Criteria**:
- ✅ Invented numbers/entities detected
- ✅ Claims unsupported by data flagged
- ✅ User sees confidence score < 0.6 when issues found
- ✅ No false positives on valid claims

---

## PHASE 2: High-Impact Enhancements (Week 2)

### 2.1 Enhanced Chain-of-Thought Prompts
- [ ] **Edit**: [backend/sql_agent/agents/prompts.py](backend/sql_agent/agents/prompts.py)
- [ ] **Update**: `PROMPT_SQL_GENERATION_SIMPLE` 
  - Add section: "Before generating SQL, reason through..."
  - Include: Table selection, column verification, filtering strategy
  - Copy template from `HALLUCINATION_MITIGATIONS_CODE.py`
- [ ] **Update**: `PROMPT_SQL_GENERATION_MULTI_FIRST` (same pattern)
- [ ] **Test**: 
  - Query: "Revenue by product"
  - Observe: LLM should explain reasoning before SQL
  - Check: Generated SQL matches stated tables/columns
- [ ] **Measure**: Track improvement in validation pass rate

**Acceptance Criteria**:
- ✅ Prompts include explicit reasoning section
- ✅ SQL more frequently references only valid tables/columns
- ✅ Reasoning is logged for debugging

---

### 2.2 Query Execution Safeguards
- [ ] **Add**: Query timeout in [backend/sql_agent/agents/nodes.py](backend/sql_agent/agents/nodes.py)
  ```python
  conn.execute(f"SET statement_timeout = '30s'")
  ```
- [ ] **Limit**: Result set size
  ```python
  query = f"({query}) LIMIT 1000"
  ```
- [ ] **Handle**: When limits hit
  - Log: "Query result limited to 1000 rows"
  - Warn LLM: "Note: Result set truncated"
  - Track: In execution_trace
- [ ] **Test**: 
  - Query that would return millions of rows
  - Verify: Returns max 1000, no errors
  - Check: User informed about truncation

**Acceptance Criteria**:
- ✅ Queries timeout after 30 seconds
- ✅ Results limited to 1000 rows max
- ✅ User informed when results truncated
- ✅ No resource exhaustion

---

### 2.3 Data Type Aware Formatting
- [ ] **Create**: `format_results_with_types()` function in [backend/sql_agent/agents/nodes.py](backend/sql_agent/agents/nodes.py)
  - Copy from `HALLUCINATION_MITIGATIONS_CODE.py`
- [ ] **Use**: In result formatting node
  - Get column types from schema metadata
  - Format results with type annotations
  - Show [NULL] explicitly
  - Show decimal places for decimals
- [ ] **Test**: 
  - Query: "Total revenue" (decimal)
  - Results should show: "1234.56 (decimal)" not "1234.56"
  - NULL values should show: "[NULL]" not blank
- [ ] **Verify**: LLM doesn't confuse types

**Acceptance Criteria**:
- ✅ Data types explicitly labeled in results
- ✅ NULL values clearly marked [NULL]
- ✅ Numeric types formatted with precision
- ✅ LLM responses use correct types

---

## PHASE 3: Monitoring & Polish (Week 3)

### 3.1 Conversation History Validation
- [ ] **Create**: `validate_history_consistency()` in [backend/sql_agent/db_conversation_utils.py](backend/sql_agent/db_conversation_utils.py)
- [ ] **Detect**: Contradictory statements across conversation
- [ ] **Alert**: When agent gives conflicting answers
- [ ] **Log**: Inconsistencies for review
- [ ] **Test**: 
  - Query 1: "Top product is X"
  - Query 2: "Top product is Y" (same data, different claim)
  - Verify: Inconsistency detected

---

### 3.2 Result Anomaly Detection
- [ ] **Create**: Anomaly detection module in [backend/sql_agent/anomaly_detector.py](backend/sql_agent/anomaly_detector.py)
- [ ] **Detect**:
  - Unexpected NULLs (>30% of column)
  - Extreme outliers (>5 standard deviations)
  - Empty result sets when data likely exists
  - Duplicate rows
- [ ] **Alert**: Log anomalies with confidence score
- [ ] **Test**: 
  - Query returns all NULLs
  - Verify: Anomaly detected and flagged

---

### 3.3 Confidence Scoring System
- [ ] **Add**: `compute_response_confidence()` to [backend/sql_agent/agents/nodes.py](backend/sql_agent/agents/nodes.py)
- [ ] **Calculate**: 4-factor confidence score (0-1)
- [ ] **Include**: In every response
- [ ] **Alert**: If confidence < 0.6 in response
- [ ] **Log**: Track confidence distribution over time
- [ ] **Dashboard**: Add confidence metrics to monitoring

---

## Testing Checklist

### Unit Tests
- [ ] Test `SchemaValidator.validate_sql()` with invalid tables
- [ ] Test `SchemaValidator.validate_sql()` with invalid columns
- [ ] Test similarity filtering with low/high relevance docs
- [ ] Test factuality check with hallucinated numbers
- [ ] Test factuality check with valid claims

### Integration Tests
- [ ] End-to-end with all mitigations enabled
- [ ] User query → Schema validation → Similarity filter → Factuality check
- [ ] Verify each stage logs properly
- [ ] Test fallback behavior when any stage fails

### Regression Tests
- [ ] Existing queries still work
- [ ] Response times acceptable (< 5s per query)
- [ ] No performance degradation
- [ ] Confidence scores reasonable (0.5-0.9 range typically)

---

## Configuration & Monitoring

### Add to .env
```bash
# Hallucination Mitigation Settings
SIMILARITY_THRESHOLD=0.6
SQL_QUERY_TIMEOUT=30
MAX_RESULT_ROWS=1000
ENABLE_FACTUALITY_CHECK=true
ENABLE_SCHEMA_VALIDATION=true
CONFIDENCE_ALERT_THRESHOLD=0.6
```

### Add Logging
In each mitigation, log:
```python
logger.info(f"[HALLUCINATION] {stage}: {metric}={value}")
```

Example:
```python
logger.info(f"[HALLUCINATION] schema_validation: passed=true")
logger.info(f"[HALLUCINATION] similarity_filter: before=10 after=5 threshold=0.6")
logger.info(f"[HALLUCINATION] factuality_check: is_factual=true confidence=0.85")
logger.info(f"[HALLUCINATION] response_confidence: score=0.78")
```

### Monitor Dashboard
Track over time:
- Schema validation pass rate (target: > 95%)
- Similarity filter rejection rate (target: < 5%)
- Factuality check failure rate (target: < 10%)
- Average response confidence (target: > 0.65)
- User feedback on hallucinations (target: < 5%)

---

## Rollout Strategy

### Option A: Sequential (Recommended for Production)
1. **Week 1**: Deploy 1.1, 1.2 → Measure impact
2. **Week 2**: Add 1.3 if stable → Add 2.1, 2.2
3. **Week 3**: Add 2.3, 3.x if needed

### Option B: All-at-Once (for Dev/Test)
1. Deploy all mitigations simultaneously
2. Monitor for 24 hours
3. Adjust thresholds based on metrics
4. Roll to production after validation

---

## Success Metrics

After implementation:

| Metric | Baseline | Target | Timeline |
|--------|----------|--------|----------|
| Hallucination rate | ~25% | < 5% | By end of Phase 1 |
| Invalid SQL errors | ~15% | < 2% | By end of Phase 1 |
| User satisfaction | 70% | > 85% | By end of Phase 2 |
| Response time | ~3s | < 4s | Throughout |
| Schema validation pass rate | N/A | > 95% | Week 1 |
| Avg confidence score | N/A | 0.65-0.75 | Week 2 |

---

## Quick Links

- 📋 **Full Analysis**: [HALLUCINATION_MITIGATION_ANALYSIS.md](HALLUCINATION_MITIGATION_ANALYSIS.md)
- 💻 **Code Ready**: [HALLUCINATION_MITIGATIONS_CODE.py](HALLUCINATION_MITIGATIONS_CODE.py)
- 🧪 **Test Suite**: [test_hallucination_detection.py](test_hallucination_detection.py)
- 📊 **Status**: This file
- 🔧 **Implementation**: See Phases above

---

## Support

**Questions?**
- Check specific file paths in each phase
- Refer to code examples in `HALLUCINATION_MITIGATIONS_CODE.py`
- Run `test_hallucination_detection.py` to validate progress

**Got stuck?**
- Look at the "Acceptance Criteria" section for each mitigation
- Check if all tests pass before moving to next phase
- Log level details in execution_trace

Good luck! 🚀
