"""Pydantic models for strict output validation of LLM reviews.

Defines the structured JSON schema that the Critic Agent must follow,
and that the Self-Healing Validator checks for compliance.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional, Literal

from pydantic import BaseModel, Field, validator


class SeverityLevel(str, Enum):
    """Severity levels for identified issues."""

    CRITICAL = "critical"  # System-breaking, security vulnerability
    HIGH = "high"  # Major bug or security risk
    MEDIUM = "medium"  # Significant issue, workarounds exist
    LOW = "low"  # Minor issue, cosmetic or edge case


class Issue(BaseModel):
    """A single identified issue in the reviewed content."""

    id: str = Field(..., description="Unique identifier for the issue")
    title: str = Field(..., description="Short title summarizing the issue")
    description: str = Field(
        ..., description="Detailed description of the issue"
    )
    severity: SeverityLevel = Field(
        ..., description="Severity level: critical, high, medium, low"
    )
    category: str = Field(
        ..., description="Category: bug, security, requirement, logic"
    )
    line_number: Optional[int] = Field(
        None, description="Line number if applicable, otherwise null"
    )
    grounded: bool = Field(
        ..., description="Whether this issue is grounded in source text"
    )
    evidence: Optional[str] = Field(
        None, description="Specific text excerpt from source that supports this issue"
    )


class ReviewResult(BaseModel):
    """Structured result from the Critic Agent review."""

    summary: str = Field(
        ..., description="High-level summary of all findings"
    )
    key_risks: List[str] = Field(
        default_factory=list,
        description="List of key risk summaries",
    )
    actionable_fixes: List[str] = Field(
        default_factory=list,
        description="List of actionable fix recommendations",
    )
    grounding_score: float = Field(
        ..., description="Score 0-1 indicating how well findings are grounded in source text"
    )
    issues: List[Issue] = Field(
        default_factory=list,
        description="List of identified issues",
    )
    total_issues: int = Field(
        default=0, description="Total number of issues found"
    )


class ReviewRequest(BaseModel):
    """Request model for review endpoints."""

    content: str = Field(
        ..., description="The text/content to review (PDF extracted text or code diff)"
    )
    source_type: Literal["pdf", "code"] = Field(
        ..., description="Type of source: pdf or code"
    )


class SelfHealInfo(BaseModel):
    """Information about self-healing loop execution."""

    attempt: int = Field(..., description="Current attempt number (1-indexed)")
    max_attempts: int = Field(
        default=3, description="Maximum number of retry attempts"
    )
    previous_errors: List[str] = Field(
        default_factory=list,
        description="Error messages from previous failed attempts",
    )
    converged: bool = Field(
        False, description="Whether the output converged to a valid schema"
    )