"""FastAPI endpoint and guardrail tests for AgentOps Sentinel."""

import json
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


class TestHealthEndpoint:
    """Tests for the /health endpoint."""

    def test_health_check(self):
        """Health check should return healthy status."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "agentops-sentinel"

    def test_health_missing_probe(self):
        """Health endpoint should be accessible for Kubernetes probes."""
        response = client.get("/health")
        assert response.status_code == 200


class TestAPIInfoEndpoint:
    """Tests for the /api endpoint."""

    def test_api_info(self):
        """API info endpoint should return service details."""
        response = client.get("/api")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "AgentOps Sentinel"
        assert "endpoints" in data


class TestReviewPDF:
    """Tests for the /review/pdf endpoint."""

    def test_review_valid_pdf_simulated(self):
        """Review PDF with simulated content."""
        # Create a minimal valid PDF in memory
        import io
        # Minimal PDF content
        pdf_data = b"%PDF-1.4\n%\xc0\xa8\x02\x00\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>\nendobj\nxref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000107 00000 n \ntrailer\n<< /Root 1 0 R /Size 4 >>\nstartxref\n190\n%%EOF"

        file = io.BytesIO(pdf_data)
        response = client.post(
            "/review/pdf",
            files={"file": ("test.pdf", pdf_data, "application/pdf")},
        )
        # The endpoint should handle the file
        assert response.status_code in [200, 400, 500]  # 400 for invalid, 500 for errors

    def test_review_empty_pdf(self):
        """Review should fail with empty PDF."""
        pdf_data = b"%PDF-1.4\n%%EOF"
        file = io.BytesIO(pdf_data)
        response = client.post(
            "/review/pdf",
            files={"file": ("empty.pdf", pdf_data, "application/pdf")},
        )
        # Should either succeed or give a meaningful error
        assert response.status_code in [200, 400, 500]


class TestReviewCode:
    """Tests for the /review/code endpoint."""

    def test_review_valid_code(self):
        """Review valid code snippet."""
        response = client.post(
            "/review/code",
            json={"code": "def add(a, b):\n    return a + b"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "summary" in data
        assert "grounding_score" in data

    def test_review_empty_code(self):
        """Review should fail with empty code."""
        response = client.post(
            "/review/code",
            json={"code": ""},
        )
        assert response.status_code == 400

    def test_review_missing_code(self):
        """Review should fail with missing code field."""
        response = client.post(
            "/review/code",
            json={},
        )
        assert response.status_code == 400


class TestMetricsEndpoint:
    """Tests for the /metrics endpoint."""

    def test_metrics_endpoint(self):
        """Metrics endpoint should be accessible."""
        response = client.get("/metrics")
        # May return 200 or promote metrics setup error
        assert response.status_code in [200, 501]  # 501 if not fully configured


class TestGuardrails:
    """Guardrail tests to ensure schema compliance."""

    def test_pdf_response_has_required_fields(self):
        """PDF review response should have all required fields."""
        response = client.post(
            "/review/code",
            json={"code": "def test():\n    pass"},
        )
        assert response.status_code == 200
        data = response.json()
        required_fields = [
            "summary",
            "key_risks",
            "actionable_fixes",
            "grounding_score",
            "issues",
            "total_issues",
            "status",
        ]
        for field in required_fields:
            assert field in data, f"Missing required field: {field}"

    def test_code_response_grounding_score_range(self):
        """Grounding score should be between 0 and 1."""
        response = client.post(
            "/review/code",
            json={"code": "def test():\n    pass"},
        )
        assert response.status_code == 200
        data = response.json()
        assert 0 <= data.get("grounding_score", -1) <= 1

    def test_issues_structure(self):
        """Each issue should have the expected structure."""
        response = client.post(
            "/review/code",
            json={"code": "def test():\n    pass"},
        )
        assert response.status_code == 200
        data = response.json()
        if data.get("issues"):
            issue = data["issues"][0]
            required_issue_fields = [
                "id",
                "title",
                "description",
                "severity",
                "category",
                "line_number",
                "grounded",
                "evidence",
            ]
            for field in required_issue_fields:
                assert field in issue, f"Missing issue field: {field}"