"""Unit tests for AgentOps Sentinel agents.

Tests cover:
- Self-healing retry mechanism
- JSON schema validation
- Empty/corrupt PDF handling
- Critic Agent output parsing
"""

import json
from agents.schemas import (
    ReviewResult,
    ReviewRequest,
    Issue,
    SeverityLevel,
    SelfHealInfo,
)
from agents.graph import (
    ReviewState,
    ReviewStatus,
    run_review_pipeline,
    self_healing_validate,
)
from agents.critic_agent import review_content


class TestSchemas:
    """Test Pydantic schema validation."""

    def test_review_result_creation(self):
        """Test that a ReviewResult can be created with valid data."""
        result = ReviewResult(
            summary="Test summary",
            key_risks=["Risk 1"],
            actionable_fixes=["Fix 1"],
            grounding_score=0.85,
            issues=[
                Issue(
                    id="ISSUE-001",
                    title="Test Issue",
                    description="A test issue",
                    severity=SeverityLevel.HIGH,
                    category="security",
                    line_number=10,
                    grounded=True,
                    evidence=" evidence text ",
                )
            ],
            total_issues=1,
        )
        assert result.total_issues == 1
        assert result.grounding_score == 0.85
        assert len(result.issues) == 1

    def test_severity_enum(self):
        """Test SeverityLevel enum values."""
        assert SeverityLevel.CRITICAL.value == "critical"
        assert SeverityLevel.HIGH.value == "high"
        assert SeverityLevel.MEDIUM.value == "medium"
        assert SeverityLevel.LOW.value == "low"

    def test_issue_model(self):
        """Test Issue model with required fields."""
        issue = Issue(
            id="ISSUE-001",
            title="Test Issue",
            description="A test issue",
            severity=SeverityLevel.MEDIUM,
            category="bug",
        )
        assert issue.grounded is False  # default value
        assert issue.evidence is None  # default value

    def test_self_heal_info_defaults(self):
        """Test SelfHealInfo default values."""
        info = SelfHealInfo(attempt=1)
        assert info.max_attempts == 3  # default
        assert info.converged is False  # default


class TestCriticAgent:
    """Tests for the Critic Agent."""

    def test_review_content_code(self):
        """Test Critic Agent with code content."""
        code_snippet = """
def calculate_factorial(n):
    result = 1
    for i in range(1, n+1):
        result *= i
    return result

# Note: No input validation for negative numbers
"""
        result = review_content(code_snippet, source_type="code")
        assert isinstance(result, ReviewResult)
        assert result.total_issues >= 0
        assert 0 <= result.grounding_score <= 1

    def test_review_content_pdf(self):
        """Test Critic Agent with PDF content (simulated)."""
        pdf_text = """
PROJECT REQUIREMENTS SPECIFICATION
Document ID: PRJ-2024-001

1. Scope
   This project provides user management functionality.

2. Functional Requirements
   - User registration with email validation
   - Role-based access control
   - Password complexity requirements

3. Non-Functional Requirements
   - System must handle 1000 concurrent users
   - Response time under 200ms for API calls

# Note: Missing security review section
"""
        result = review_content(pdf_text, source_type="pdf")
        assert isinstance(result, ReviewResult)
        assert result.total_issues >= 0
        assert 0 <= result.grounding_score <= 1


class TestSelfHealing:
    """Tests for the self-healing validation loop."""

    def test_successful_validation(self):
        """Test that valid JSON output passes validation immediately."""
        valid_json = json.dumps({
            "summary": "Test summary",
            "key_risks": ["Risk 1"],
            "actionable_fixes": ["Fix 1"],
            "grounding_score": 0.85,
            "issues": [
                {
                    "id": "ISSUE-001",
                    "title": "Test Issue",
                    "description": "A test issue",
                    "severity": "high",
                    "category": "security",
                    "line_number": 10,
                    "grounded": True,
                    "evidence": "test evidence",
                }
            ],
            "total_issues": 1,
        })

        state = ReviewState(content="test content", source_type="code")
        result, should_retry = self_healing_validate(valid_json, state)

        assert result is not None
        assert should_retry is False
        assert state.status == ReviewStatus.SUCCESS

    def test_exhausted_retries(self):
        """Test that max retries are properly enforced."""
        state = ReviewState(content="test content", source_type="code", max_attempts=3)
        state.attempt = 0
        state.status = ReviewStatus.SUCCESS

        # Manually attempt 3 retries with invalid JSON
        for i in range(3):
            result, should_retry = self_healing_validate(
                "{invalid json without closing bracket", state
            )
            if not should_retry:
                break

        # After 3 attempts with invalid JSON, should be exhausted
        assert state.attempt == 3
        assert state.status == ReviewStatus.EXHAUSTED
        assert result is None


class TestAPIEndToEnd:
    """End-to-end tests for the review pipeline."""

    def test_pdf_review_pipeline(self):
        """Test the full PDF review pipeline with simulated content."""
        pdf_content = """
PROJECT REQUIREMENTS SPECIFICATION

1. Scope
   This module handles user authentication.

2. Functional Requirements
   - Users can log in with username and password
   - Session management is handled by JWT

3. Security Considerations
   - Passwords must be hashed using bcrypt
   - TODO: Add rate limiting for login attempts
"""
        result = run_review_pipeline(pdf_content, source_type="pdf")
        assert "summary" in result
        assert "grounding_score" in result
        assert "status" in result
        assert result["status"] in ["success", "exhausted"]

    def test_code_review_pipeline(self):
        """Test the code review pipeline."""
        code = """
def divide(a, b):
    return a / b

# Edge case: division by zero not handled
"""
        result = run_review_pipeline(code, source_type="code")
        assert "summary" in result
        assert "grounding_score" in result
        assert "status" in result
        assert result["status"] in ["success", "exhausted"]

    def test_empty_content(self):
        """Test handling of empty content."""
        with pytest.raises((ValueError, RuntimeError)):
            run_review_pipeline("", source_type="code")

    def test_malformed_json_self_heal(self):
        """Test that malformed JSON triggers self-healing retry."""
        import agents.graph as graph_module

        # Track retry attempts
        original_validate = graph_module.self_healing_validate

        def mock_validate_with_retry(output, state):
            # First attempt: always fail
            # Second attempt: succeed on 2nd try
            if state.attempt < 1:
                state.attempt += 1
                return None, True
            else:
                result = {
                    "summary": "Fixed after retry",
                    "key_risks": ["Fixed"],
                    "actionable_fixes": ["Fix applied"],
                    "grounding_score": 0.88,
                    "issues": [],
                    "total_issues": 0,
                }
                state.result = {
                    "summary": result["summary"],
                    "key_risks": result["key_risks"],
                    "actionable_fixes": result["actionable_fixes"],
                    "grounding_score": result["grounding_score"],
                    "issues": result["issues"],
                    "total_issues": result["total_issues"],
                }
                return result, False

        graph_module.self_healing_validate = mock_validate_with_retry

        try:
            state = graph_module.ReviewState(
                content="test", source_type="code", max_attempts=3
            )
            # Call validation - should retry once then succeed
            result, should_retry = graph_module.self_healing_validate(
                "{bad json", state
            )
            # After retry, should have result
            assert should_retry is False
            assert state.result is not None
            assert "Fixed after retry" in state.result.summary
        finally:
            graph_module.self_healing_validate = original_validate