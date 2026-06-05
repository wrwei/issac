# Isaac Agent Service — Documentation Index

**What this repo is:** `issac` is a standalone Python/FastAPI **AI agent microservice** (LangGraph + DeepSeek) for the Principia platform. It exposes `POST /ai/chat`, runs an agentic tool loop, and reaches Principia **only** over HTTP (forwarding the user's JWT). It is developed and tested entirely against a bundled mock — **no Principia, MongoDB, or Java needed to build or test it.**

**v1 scope = 6 tools:** `create_project`, `list_projects`, `get_project`, `create_metamodel`, `run_eol_sysml`, `run_eol_gsn` (4 non-EOL + 2 EOL).

> ⛔ **EMF / Ecore tools are DEFERRED** (Ecore metamodel CRUD, EMF instances, codegen — 20 tools). That backend is subject to change, so they are **out of v1**. The audited detail is preserved in [`api/_deferred/EMF_API.md`](api/_deferred/EMF_API.md) for later re-activation. `list_generated_services` was dropped (no endpoint).

## Read in this order

1. **[DESIGN_SPEC.md](DESIGN_SPEC.md)** — the why and the architecture: decisions, topology (frontend → Node proxy → agent), JWT passthrough, LangGraph + MongoDB checkpointer, contract/mock boundary, integration (copy-at-release).
2. **[API_REFERENCE.md](API_REFERENCE.md)** — the **authoritative v1 outbound contract**: every backend endpoint the 6 tools call (method, path, body, response, auth, gotchas), the verbatim tool descriptions (§6), the per-request context block format (§7), and full JSON examples for happy + error paths (§8). Build the tools and the mock against this.
3. **[prompts/](prompts/)** — the **verbatim system-prompt bodies** ported from Principia (`default`, `domain-model`, `requirement`, `state-machine`, `gsn`, and the appended `eol_reference`). Task 6 of the plan copies these into Python modules.
4. **[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)** — the task-by-task TDD build plan (scaffold → schemas → PrincipiaClient → tools → prompts → LangGraph → `/ai/chat` → mock → packaging → CI). Steps use `- [ ]` checkboxes.

**Self-sufficiency claim:** after these four, a colleague can implement v1 Isaac end-to-end against the bundled mock with **no need to grep Principia source.** If you find a place where you do need to look at Principia, please add the missing detail to the docs and open a PR — the goal is to keep the gap closed.

## Reference (out of v1 scope — for future tools)

The [`api/`](api/) folder holds full, code-audited route inventories for the wider platform, so domain-specific tools can be added later via the same table-driven pattern:

| Doc | Domain | v1 access |
|---|---|---|
| [api/SYSML_API.md](api/SYSML_API.md) | SysML v2 (95+ types) | via EOL only |
| [api/GSN_API.md](api/GSN_API.md) | GSN assurance cases | via EOL only |
| [api/CAE_API.md](api/CAE_API.md) | Claims-Arguments-Evidence | none yet |
| [api/DIGITAL_TWIN_API.md](api/DIGITAL_TWIN_API.md) | Digital Twin + Modelica/FMU sim | none yet |
| [api/TRACEABILITY_API.md](api/TRACEABILITY_API.md) | Cross-model traceability | none yet |
| [api/_deferred/EMF_API.md](api/_deferred/EMF_API.md) | EMF / Ecore (metamodel, instances, codegen) | **deferred** |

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
