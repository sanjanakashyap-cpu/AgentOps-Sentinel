"""FastAPI application for AgentOps Sentinel.

Provides endpoints for:
- POST /review/pdf: Review a PDF document
- POST /review/code: Review code snippets or PR diffs
- GET /health: Health check
- GET /metrics: Prometheus metrics
"""

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from agents.graph import run_review_pipeline
from prometheus_fastapi_instrumentator import PrometheusFastApiInstrumentator

app = FastAPI(
    title="AgentOps Sentinel API",
    description="Production-ready AI engineering system with multi-agent review workflow",
    version="1.0.0",
)

# Instrument Prometheus metrics
instrumentator = PrometheusFastAPIInstrumentator()
instrumentator.instrument(app).expose(app, endpoint="/metrics", tag="metrics")


@app.post("/review/pdf")
async def review_pdf(file: UploadFile = File(...)):
    """Review a PDF document for bugs, security risks, and logical gaps.

    Args:
        file: PDF file to review

    Returns:
        Structured findings with summary, key risks, actionable fixes, and grounding score
    """
    if not file.content_type or not file.content_type.startswith("application/pdf"):
        raise HTTPException(status_code=400, detail="File must be a PDF")

    # Read the uploaded file
    pdf_content = await file.read()

    if not pdf_content:
        raise HTTPException(status_code=400, detail="Empty PDF file")

    try:
        result = await run_review_pipeline(pdf_content, "pdf")
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/review/code")
async def review_code(code: str = ...):
    """Review code snippet or PR diff for security and logic issues.

    Args:
        code: Code snippet or PR diff text

    Returns:
        Structured findings with security risks and logic issues
    """
    if not code or not code.strip():
        raise HTTPException(status_code=400, detail="Code snippet cannot be empty")

    try:
        result = await run_review_pipeline(code, "code")
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health_check():
    """Health check endpoint used by Docker and Kubernetes probes."""
    return JSONResponse(
        content={"status": "healthy", "service": "agentops-sentinel"},
        status_code=200,
    )


@app.get("/api")
async def api_info():
    """API information endpoint."""
    return {
        "service": "AgentOps Sentinel",
        "version": "1.0.0",
        "endpoints": [
            "POST /review/pdf - Review PDF documents",
            "POST /review/code - Review code snippets/PR diffs",
            "GET /health - Health check",
            "GET /metrics - Prometheus metrics",
        ],
    }