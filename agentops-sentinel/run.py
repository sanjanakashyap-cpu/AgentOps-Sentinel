#!/usr/bin/env python
"""Run the AgentOps Sentinel FastAPI server."""

import sys
import os

# Add project directories to path
sys.path.insert(0, r'C:\Users\hp\Documents\Default Project\agentops-sentinel')
sys.path.insert(0, r'C:\Users\hp\Documents\Default Project\agentops-sentinel\app')

from app.main import app
import uvicorn

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)