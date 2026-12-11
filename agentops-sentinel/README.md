# AgentOps Sentinel

## Production-Ready AI Engineering System

AgentOps Sentinel combines an agentic AI workflow with a complete DevOps lifecycle to provide automated code and document review.

### The AI Problem It Solves

When teams submit code pull requests (PRs) or technical PDFs (like project reports, SRS docs, or policies), manual review is slow, and single-prompt LLM scripts often hallucinate or break JSON schemas.

### Multi-Agent Workflow

#### 1. Ingestion & Parser Agent
- Extracts clean text/code diffs from uploaded PDFs (pypdf) or GitHub PR snippets
- Chunks content for analysis

#### 2. Technical Critic Agent
- Analyzes content for bugs, security risks (e.g., hardcoded secrets, SQL injection)
- Missing requirements, or logical gaps
- Outputs a structured JSON report with severity scores

#### 3. Self-Healing Validator Node
- Checks whether the Critic Agent's output strictly follows the Pydantic JSON schema
- Stays grounded in the source text
- If the LLM hallucinates or returns malformed JSON, this node automatically catches the error,
  feeds the validation traceback back to the Critic Agent, and retries (up to 3 times)
- Before returning a verified response

### DevOps / LLMOps Layer

The entire AI service is:
- **Version-controlled** in Git
- **Tested automatically** via Jenkins
- **Containerized** with Docker
- **Orchestrated and auto-scaled** on Kubernetes
- **Configured** with Ansible
- **Monitored** in real time with Prometheus & Grafana
- **Provisioned** via Terraform

### Repository Structure

```
agentops-sentinel/
├── app/                    # FastAPI application
│   ├── main.py             # API endpoints
│   ├── agents/             # LangGraph multi-agent system
│   │   ├── graph.py        # State machine + self-healing retry loop
│   │   ├── parser_agent.py # PDF & code diff extraction
│   │   ├── critic_agent.py # LLM review & structured scoring
│   │   └── schemas.py      # Pydantic models for validation
│   └── requirements.txt
├── tests/                  # pytest test suite
├── docker/                 # Docker configuration
├── k8s/                    # Kubernetes manifests
├── jenkins/              # CI/CD pipeline
├── ansible/              # Infrastructure automation
├── monitoring/           # Prometheus & Grafana
├── terraform/            # IaC provisioning
└── README.md               # This file
```

### Quick Start

See each directory's README for specific setup steps. Full documentation is available in the
project wiki.

---

## Architecture Diagram

![AgentOps Sentinel Architecture](https://raw.githubusercontent.com/your-agentops/agentops-sentinel/main/docs/architecture.png)

## Setup Steps

1. **Git & Repo Hygiene**: Initialize repo with main and dev branches
2. **Build AI Agents**: Implement the multi-agent workflow
3. **Containerize**: Dockerize the FastAPI application
4. **CI/CD**: Set up Jenkins pipeline
5. **Kubernetes**: Deploy and auto-scale on K8s
6. **Observability**: Configure Prometheus & Grafana monitoring
7. **Infrastructure as Code**: Provision with Terraform