# Isaac Agent Cohort

A standalone Python/FastAPI AI agent microservice for the Principia platform. Isaac is a **cohort of specialist agents** — a LangGraph supervisor routes each chat turn to one or more per-product specialists (Projects, Reliability/FMEA, Traceability, Modelling/SysML, Assurance/GSN) and merges their results.

**v1 scope:** supervisor + 5 specialists over ~43 tools (hybrid: direct REST + EOL).

## Quick Start

```bash
# Create and activate environment
conda create -n issac python=3.11 -y
conda activate issac

# Install dependencies
pip install -r requirements-dev.txt

# Start the mock Principia backend (port 3000)
uvicorn mock_principia.main:app --port 3000 &

# Start the agent service (port 8083)
uvicorn app.main:app --reload --port 8083 &

# Test it
curl -X POST http://localhost:8083/ai/chat \
  -H "Authorization: Bearer test-jwt" \
  -H "Content-Type: application/json" \
  -d '{"message":"hi","userId":"u1","threadId":"t1","mode":"default"}'
```

## Architecture

```
Frontend → Node proxy → Isaac (FastAPI + LangGraph)
                            │
                   Supervisor (LLM router)
                   ~5 handoff tools only
                    /    |    |    \    \
             Projects  FMEA  Trace  SysML  GSN
             (3 tools) (25)   (13)   (1)    (1)
                    \    |    |    /    /
                 PrincipiaClient (forwarded JWT)
```

## Development

```bash
# Run all tests
pytest -v

# Run against mock (no external dependencies needed)
uvicorn mock_principia.main:app --port 3000
# In another terminal:
uvicorn app.main:app --reload --port 8083
```

## Docs

- [Design Spec](docs/DESIGN_SPEC.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [API Reference](docs/API_REFERENCE.md)
- [FMEA API](docs/api/FMEA_API.md)
- [Traceability API](docs/api/TRACEABILITY_API.md)

## Environment

Copy `.env.example` to `.env` and configure:

| Variable | Default | Description |
|---|---|---|
| `DEEPSEEK_API_KEY` | — | DeepSeek API key |
| `NODE_API_URL` | `http://localhost:3000` | Principia Node backend URL |
| `MONGODB_URI` | `mongodb://localhost:27017/principia` | MongoDB for checkpoints |

## License

Proprietary — Principia platform component.
