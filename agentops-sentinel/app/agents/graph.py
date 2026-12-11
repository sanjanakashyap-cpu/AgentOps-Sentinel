"""LangGraph multi-agent state machine + self-healing retry loop.

This module implements the core workflow:
1. Parser Agent extracts text from PDF or code
2. Critic Agent analyzes the content
3. Self-Healing Validator checks if output follows Pydantic schema
4. If malformed, retry up to 3 times with feedback to Critic Agent
"""

import logging
import time
from enum import Enum
from typing import Callable, Optional, Dict, Any, Tuple

from agents.schemas import (
    ReviewRequest,
    ReviewResult,
    SelfHealInfo,
    SeverityLevel,
)
from agents.parser_agent import parse_pdf_bytes
from agents.critic_agent import review_content, _simulate_llm_review

logger = logging.getLogger(__name__)


# Maximum number of self-healing retries
MAX_HEAL_ATTEMPTS = 3


class ReviewStatus(str, Enum):
    """Status of the review pipeline."""

    SUCCESS = "success"
    FAILED = "failed"
    EXHAUSTED = "exhausted"  # Max retries exceeded


class ReviewState:
    """State object that tracks the progress of the review pipeline."""

    def __init__(
        self,
        content: str,
        source_type: str,
        max_attempts: int = MAX_HEAL_ATTEMPTS,
    ):
        self.content = content
        self.source_type = source_type
        self.max_attempts = max_attempts
        self.attempt = 0
        self.status = ReviewStatus.SUCCESS
        self.result: Optional[ReviewResult] = None
        self.heal_info: SelfHealInfo = SelfHealInfo(attempt=0, max_attempts=max_attempts)
        self.error_trace: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Convert state to dictionary for serialization."""
        return {
            "content": self.content,
            "source_type": self.source_type,
            "attempt": self.attempt,
            "status": self.status.value,
            "result": self.result.model_dump() if self.result else None,
            "heal_info": self.heal_info.model_dump(),
            "error_trace": self.error_trace,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReviewState":
        """Create state from dictionary."""
        state = cls(
            content=data.get("content", ""),
            source_type=data.get("source_type", "code"),
            max_attempts=data.get("max_attempts", MAX_HEAL_ATTEMPTS),
        )
        state.attempt = data.get("attempt", 0)
        status_val = data.get("status", "success")
        state.status = ReviewStatus(status_val) if status_val in ReviewStatus.__members__ else ReviewStatus.SUCCESS
        if data.get("result") and isinstance(data["result"], dict):
            from agents.schemas import ReviewResult
            state.result = ReviewResult(**data["result"])
        if data.get("heal_info") and isinstance(data["heal_info"], dict):
            from agents.schemas import SelfHealInfo
            state.heal_info = SelfHealInfo(**data["heal_info"])
        state.error_trace = data.get("error_trace", "")
        return state


def _validate_and_fix_llm_output(
    raw_output: str,
) -> Tuple[Optional[ReviewResult], Optional[str]]:
    """Try to parse and validate LLM output.

    Returns:
        Tuple of (review_result, error_message)
        - If successful: (ReviewResult, None)
        - If failed: (None, error_message describing the validation failure)
    """
    try:
        # Try to parse JSON
        start_idx = raw_output.index("{")
        end_idx = raw_output.rfind("}") + 1
        json_str = raw_output[start_idx:end_idx]

        parsed = json.loads(json_str)

        # Validate with Pydantic
        result = ReviewResult(**parsed)

        # Post-validation: ensure grounding consistency
        for issue in result.issues:
            if not issue.grounded and issue.evidence:
                issue.evidence = None

        return result, None

    except (json.JSONDecodeError, ValueError, IndexError) as e:
        error_msg = f"Validation error: {e}"
        return None, error_msg


def _run_critic_agent(
    state: ReviewState,
) -> Tuple[Optional[ReviewResult], str]:
    """Run the Critic Agent on the current state content.

    Returns:
        Tuple of (review_result, error_message)
    """
    attempt_num = state.attempt + 1  # 1-indexed for display

    try:
        result = review_content(state.content, state.source_type)

        # Update heal info
        state.heal_info = type(
            state.heal_info,
            (type(state.heal_info),),
            {
                "attempt": attempt_num,
                "max_attempts": state.max_attempts,
                "previous_errors": state.heal_info.previous_errors
                + [state.error_trace]
                if state.error_trace
                else state.heal_info.previous_errors,
                "converged": True,
            },
        )()

        return result, ""

    except ValueError as e:
        error_msg = str(e)
        state.heal_info = type(
            state.heal_info,
            (type(state.heal_info),),
            {
                "attempt": attempt_num,
                "max_attempts": state.max_attempts,
                "previous_errors": state.heal_info.previous_errors
                + [error_msg]
                if error_msg
                else state.heal_info.previous_errors,
                "converged": False,
            },
        )()
        return None, error_msg


def self_healing_validate(
    raw_output: str,
    state: ReviewState,
) -> Tuple[Optional[ReviewResult], bool]:
    """Self-healing validation loop.

    Tries to validate the raw LLM output. If it fails, feeds the error back
    to the Critic Agent and retries (up to max_attempts).

    Args:
        raw_output: The raw output string from the LLM
        state: Current review state

    Returns:
        Tuple of (validated_result, should_retry)
        - validated_result: The parsed ReviewResult if successful, None otherwise
        - should_retry: Whether another retry attempt should be made
    """
    result, error = _validate_and_fix_llm_output(raw_output)

    if result is not None:
        # Output is valid - return it
        state.result = result
        return result, False

    # Output is invalid - retry if we have attempts remaining
    state.attempt += 1
    state.heal_info.attempt = state.attempt

    if state.attempt >= state.max_attempts:
        # Exhausted all attempts
        state.status = ReviewStatus.EXHAUSTED
        return None, False

    # Feed the error back to the Critic Agent and retry
    logger.warning(
        f"LLM output validation failed (attempt {state.attempt}/{state.max_attempts}): {error}"
    )

    # Update error trace in state
    state.error_trace = error

    # Return indicating we should retry
    return None, True


def run_review_pipeline(
    content: str, source_type: str = "code"
) -> dict:
    """Run the complete multi-agent review pipeline with self-healing.

    Args:
        content: The text/content to review (PDF extracted text or code diff)
        source_type: Type of source: "pdf" or "code"

    Returns:
        Dict with review findings structured for API response
    """
    # Initialize state
    state = ReviewState(content=content, source_type=source_type)

    # Phase 1: Parse the content (if PDF, extract text)
    if source_type == "pdf":
        from agents.parser_agent import parse_pdf_bytes

        parsed_sections, metadata = parse_pdf_bytes(content)
        # Combine all extracted text into a single string for review
        combined_text = " ".join(
            s.content for s in parsed_sections if s.content
        )
        state.content = combined_text

    # Phase 2: Run the multi-agent workflow with self-healing
    max_retries = state.max_attempts
    retry_count = 0

    while retry_count <= max_retries:
        # Run the Critic Agent
        critic_result, retry = _run_critic_agent(state)

        if critic_result is not None:
            # Critic Agent succeeded
            state.result = critic_result
            break

        # Check if we should retry
        if not retry or state.attempt >= state.max_attempts:
            # Exhausted retries or explicit no-retry
            break

        retry_count += 1

    # Phase 3: Build the API response
    if state.result:
        result = state.result
    else:
        # Fallback result when all retries exhausted
        result = ReviewResult(
            summary="Review failed: Could not obtain valid analysis after maximum retries.",
            key_risks=["Maximum self-healing retry count exceeded"],
            actionable_fixes=[
                "Review the input content manually",
                "Check if the LLM is available and functioning properly",
            ],
            grounding_score=0.0,
            issues=[],
            total_issues=0,
        )

    # Prepare the response
    response = {
        "summary": result.summary,
        "key_risks": result.key_risks,
        "actionable_fixes": result.actionable_fixes,
        "grounding_score": result.grounding_score,
        "issues": [
            {
                "id": issue.id,
                "title": issue.title,
                "description": issue.description,
                "severity": issue.severity.value,
                "category": issue.category,
                "line_number": issue.line_number,
                "grounded": issue.grounded,
                "evidence": issue.evidence,
            }
            for issue in result.issues
        ],
        "total_issues": result.total_issues,
        "self_heal_info": {
            "attempts": state.heal_info.attempt,
            "max_attempts": state.heal_info.max_attempts,
            "converged": state.heal_info.converged,
            "total_retries": state.attempt,
        },
        "status": state.status.value,
    }

    return response