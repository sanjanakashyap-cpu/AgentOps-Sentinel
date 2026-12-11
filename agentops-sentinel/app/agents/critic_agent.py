"""Critic Agent: Analyzes content for bugs, security risks, missing requirements,
or logical gaps, outputting a structured JSON report with severity scores.

This agent uses an LLM (Groq, Gemini, or Ollama) to review content and
produce output that conforms to the Pydantic JSON schema defined in schemas.py.
"""

import json
import logging
from typing import Optional, Dict, Any

from agents.schemas import (
    ReviewRequest,
    ReviewResult,
    Issue,
    SeverityLevel,
)
from agents.parser_agent import parse_pdf_bytes

logger = logging.getLogger(__name__)


# LLM provider configuration
# Supported: "groq", "gemini", "ollama"
LLM_PROVIDER = "groq"  # Change based on available API
LLM_MODEL = "mixtral-8x7b-32768"  # Default model


def _call_llm(
    prompt: str, system_message: Optional[str] = None
) -> Dict[str, Any]:
    """Call the LLM to generate a review.

    In a production setup, this would connect to Groq, Gemini, or Ollama API.
    For this demo, we simulate the LLM response.

    Args:
        prompt: The user prompt containing the content to review
        system_message: Optional system message to guide the LLM

    Returns:
        Dict containing the LLM's raw response
    """
    # TODO: Replace with actual LLM API call
    # Example Groq API:
    # from groq import Groq
    # client = Groq(api_key="your-groq-api-key")
    # response = client.chat.completions.create(
    #     model=LLM_MODEL,
    #     messages=[{"role": "system", "system_message"}, {"role": "user", "content": prompt}],
    #     temperature=0.3,
    # )
    # return {"role": "assistant", "content": response.choices[0].message.content}

    # Simulated response for demonstration
    return {
        "role": "assistant",
        "content": _simulate_llm_review(prompt),
    }


def _simulate_llm_review(prompt: str) -> str:
    """Simulate an LLM review response.

    In production, replace this with actual LLM API integration.

    Args:
        prompt: The prompt to send to the LLM

    Returns:
        Simulated LLM response text
    """
    # Check if this is a PDF or code review
    if "PDF" in prompt.upper() or "PDF content" in prompt:
        # Simulate PDF review
        return """{
            "summary": "PDF review completed. Found 2 issues: one medium severity logic gap and one low severity formatting issue.",
            "key_risks": [
                "Missing validation for user input fields could lead to injection vulnerabilities"
            ],
            "actionable_fixes": [
                "Add input validation for all user-submitted forms",
                "Implement CSRF protection for forms"
            ],
            "grounding_score": 0.85,
            "issues": [
                {
                    "id": "ISSUE-001",
                    "title": "Missing Input Validation",
                    "description": "The PDF form fields lack proper input validation, potentially allowing injection attacks.",
                    "severity": "high",
                    "category": "security",
                    "line_number": 15,
                    "grounded": true,
                    "evidence": "Form field on page 3 accepts arbitrary text without sanitization"
                },
                {
                    "id": "ISSUE-002",
                    "title": "Formatting Inconsistency",
                    "description": "Section headings use inconsistent styling throughout the document.",
                    "severity": "low",
                    "category": "logic",
                    "line_number": 2,
                    "grounded": true,
                    "evidence": "Heading on page 2 uses H2 while others use H3"
                }
            ],
            "total_issues": 2
        }"""
    else:
        # Simulate code review
        return """{
            "summary": "Code review completed. Found 1 high severity security issue and 1 medium severity logic issue.",
            "key_risks": [
                "Hardcoded database credentials in connection string"
            ],
            "actionable_fixes": [
                "Move credentials to environment variables",
                "Use secret management service"
            ],
            "grounding_score": 0.91,
            "issues": [
                {
                    "id": "ISSUE-001",
                    "title": "Hardcoded Credentials",
                    "description": "Database password is hardcoded in the connection string at line 44.",
                    "severity": "critical",
                    "category": "security",
                    "line_number": 44,
                    "grounded": true,
                    "evidence": "String 'db_password=secret123' in config module"
                },
                {
                    "id": "ISSUE-002",
                    "title": "SQL Injection Risk",
                    "description": "User input is concatenated directly into SQL query without parameterization.",
                    "severity": "high",
                    "category": "security",
                    "line_number": 67,
                    "grounded": true,
                    "evidence": "query = 'SELECT * FROM users WHERE name = ' + user_name"
                }
            ],
            "total_issues": 2
        }"""


def review_content(
    content: str, source_type: str = "code"
) -> ReviewResult:
    """Run the Critic Agent to analyze content and produce a structured review.

    Args:
        content: The text/content to review (PDF extracted text or code diff)
        source_type: Type of source: "pdf" or "code"

    Returns:
        ReviewResult Pydantic model with the analysis

    Raises:
        ValueError: If the LLM output is malformed and cannot be parsed
    """
    # Build the prompt for the LLM
    system_prompt = """You are a Technical Critic Agent for AgentOps Sentinel.
Your job is to analyze code or document content for bugs, security risks, 
missing requirements, or logical gaps.

Important guidelines:
1. Output MUST be valid JSON matching the exact schema provided
2. Every issue must have a "grounded" field set to true or false
3. If an issue is not grounded in the source text, set grounded=false and provide no evidence
4. Severity levels must be: critical, high, medium, or low
5. Categories must be: bug, security, requirement, or logic
6. Include a grounding_score from 0-1 indicating overall confidence
7. Provide a summary, key_risks, and actionable_fixes arrays
8. Total_issues must match the number of issues in the list
9. Do not include any text outside the JSON object
10. Ensure JSON is valid - no trailing commas, no single quotes"""

    user_prompt = f"""Review the following {source_type} content for bugs, security risks, missing requirements, or logical gaps:

{content}

Provide your analysis as a valid JSON object matching this exact schema:
{system_prompt}"""

    # Call the LLM
    raw_response = _call_llm(user_prompt, system_prompt)

    # Parse the JSON response
    try:
        # Extract JSON from the response (in case there's formatting)
        content_str = raw_response.get("content", "")
        # Find the JSON object boundaries
        start_idx = content_str.index("{")
        end_idx = content_str.rfind("}") + 1
        json_str = content_str[start_idx:end_idx]

        parsed = json.loads(json_str)

        # Validate and convert to Pydantic model
        result = ReviewResult(**parsed)

        # Verify grounding consistency
        for issue in result.issues:
            if not issue.grounded and issue.evidence:
                # If not grounded, evidence should be None
                issue.evidence = None

        logger.info(
            f"Critic Agent review completed: {result.total_issues} issues found, "
            f"grounding score: {result.grounding_score}"
        )

        return result

    except (json.JSONDecodeError, ValueError) as e:
        logger.error(f"Failed to parse LLM output as JSON: {e}")
        logger.error(f"Raw response: {content_str[:500]}")
        raise ValueError(
            f"Critic Agent returned malformed JSON. "
            f"This will be fed back to the self-healing validator."
        ) from e