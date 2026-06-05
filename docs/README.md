# Isaac Agent Service — Documentation Index

**What this repo is:** `issac` is a standalone Python/FastAPI **AI agent microservice** (LangGraph + DeepSeek) for the Principia platform. It exposes `POST /ai/chat`, runs an agentic tool loop, and reaches Principia **only** over HTTP (forwarding the user's JWT). It is developed and tested entirely against a bundled mock — **no Principia, MongoDB, or Java needed to build or test it.**

**v1 scope = ~43 tools (hybrid):** direct REST tools for **Projects** (3) + **FMEA / FMECA / FMEDA** (25) + **Traceability** (13); EOL tools for **SysML** and **GSN** (2). Full catalogue with descriptions, endpoints, and arg schemas: [`API_REFERENCE.md` §7](API_REFERENCE.md#7-complete-v1-tool-catalogue).

> **Why hybrid?** SysML and GSN have 100+ element types — binding one tool per route would explode the LLM's tool list past the ~50–100 selection-accuracy boundary. EOL is one tool that gives the agent full programmatic access via the Epsilon Object Language. FMEA + Traceability are narrower, mutation-heavy surfaces where typed argument schemas and atomic per-call semantics matter more — direct REST tools fit them naturally.

> EMF / Ecore tools, `create_metamodel`, and `list_generated_services` are **excluded from v1.** The Ecore backend surface is unstable and the LLM-facing capability hints around those tools are not worth carrying. If/when the EMF backend stabilizes, re-audit and add tools then.

## Read in this order

1. **[DESIGN_SPEC.md](DESIGN_SPEC.md)** — the why and the architecture: decisions, topology (frontend → Node proxy → agent), JWT passthrough, LangGraph + MongoDB checkpointer, contract/mock boundary, integration (copy-at-release).
2. **[API_REFERENCE.md](API_REFERENCE.md)** — the **authoritative v1 outbound contract**: every backend endpoint the ~43 tools call (method, path, body, response, auth, gotchas), the [complete v1 tool catalogue §7](API_REFERENCE.md#7-complete-v1-tool-catalogue), the per-request context block format (§8), and full JSON examples for happy + error paths (§9). Build the tools and the mock against this.
3. **[api/FMEA_API.md](api/FMEA_API.md)** + **[api/TRACEABILITY_API.md](api/TRACEABILITY_API.md)** — the detailed per-domain audits for the two new-in-v1 surfaces. Read these for the data shapes, derived-field rules, cross-collection element resolution, and the digital-thread report.
4. **[prompts/](prompts/)** — the system-prompt bodies ported from Principia for the 5 modes (`default`, `domain-model`, `requirement`, `state-machine`, `gsn`) plus the appended `eol_reference`. Task 6 of the plan copies these into Python modules. *Note: the v1 ports diverge from legacy by (a) removing EMF/Ecore content and (b) adding the new FMEA + Traceability capabilities — each prompt doc explains its divergence.*
5. **[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)** — the task-by-task TDD build plan (scaffold → schemas → PrincipiaClient → tools → prompts → LangGraph → `/ai/chat` → mock → packaging → CI). Steps use `- [ ]` checkboxes.

**Self-sufficiency claim:** after these five, a colleague can implement v1 Isaac end-to-end against the bundled mock with **no need to grep Principia source.** If you find a place where you do need to look at Principia, please add the missing detail to the docs and open a PR — the goal is to keep the gap closed.

## Reference (per-domain audits)

The [`api/`](api/) folder holds full, code-audited route inventories. **FMEA** and **Traceability** are bound as direct REST tools in v1. **SysML v2** and **GSN** are reached via EOL only in v1 (one tool each) — their docs are the reference for *future* direct REST tools. **CAE** and **Digital Twin** are not bound yet.

| Doc | Domain | v1 access |
|---|---|---|
| [api/FMEA_API.md](api/FMEA_API.md) | FMEA / FMECA / FMEDA | **direct REST (25 tools)** |
| [api/TRACEABILITY_API.md](api/TRACEABILITY_API.md) | Cross-model traceability + digital thread | **direct REST (13 of 23 routes bound)** |
| [api/SYSML_API.md](api/SYSML_API.md) | SysML v2 (95+ types) | via EOL only |
| [api/GSN_API.md](api/GSN_API.md) | GSN assurance cases | via EOL only |
| [api/CAE_API.md](api/CAE_API.md) | Claims-Arguments-Evidence | none yet |
| [api/DIGITAL_TWIN_API.md](api/DIGITAL_TWIN_API.md) | Digital Twin + Modelica/FMU sim | none yet |

## Quick start (once the code exists per the plan)

```bash
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn mock-principia.main:app --port 3000        # bundled Principia mock
uvicorn app.main:app --reload --port 8083          # the agent
# then POST /ai/chat with an Authorization: Bearer <jwt> header
```

## Authoritative source note

Every API claim here was produced by a read-only audit of the Principia backend (Node `principia_prototype/server/core/` + Java `java-services/`). If the running backend and these docs disagree, **the running backend wins** — update the doc (and the formal contract) to match.
