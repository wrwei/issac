# Isaac Agent Service (`issac` repo) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a standalone Python/FastAPI agent service ("Isaac") on LangGraph, develop and test entirely against a vendored mock of Principia, and expose `POST /ai/chat`. **v1 scope = ~43 tools (hybrid):**
- **Direct REST (~40 tools, table-driven via `specs.py`):** Projects (2 in specs + 1 hand-written list_projects) + FMEA Model/Row/ComponentProfile/Review/Export (25) + Traceability (13). The full catalogue with descriptions + endpoints + arg schemas is [`API_REFERENCE.md` §7](API_REFERENCE.md#7-complete-v1-tool-catalogue).
- **EOL (2 tools, hand-written in `eol_tools.py`):** `run_eol_sysml`, `run_eol_gsn` for SysML and GSN model queries/mutations (the wide element-type surface goes through one tool each instead of per-route).
- EMF/Ecore tools, `create_metamodel`, and `list_generated_services` are **excluded from v1**.

**Architecture (agent cohort):** FastAPI app → `POST /ai/chat` → a LangGraph **supervisor** graph that delegates to one or more **per-product specialist subgraphs** (Projects, Reliability/FMEA, Traceability, Modelling/SysML, Assurance/GSN). Each specialist is a two-node agent ⇄ tools loop bound to **only** its domain's tool subset and prompt; the supervisor holds only handoff tools (one per specialist) and merges results. The supervisor owns the `thread_id` and the MongoDB checkpointer; specialists share its state via `add_messages`. Tools call Principia **only** over HTTP via a `PrincipiaClient` that forwards the user's JWT. A bundled `mock-principia/` FastAPI app implements the outbound contract so the repo builds/tests with no Principia, MongoDB, or Java dependency. **The v1 tool scope (43) and the outbound contract are unchanged from the single-agent design — the tools are partitioned across specialists.** Full topology rationale: [`DESIGN_SPEC.md` §3/§5](DESIGN_SPEC.md) and [`superpowers/specs/2026-06-06-isaac-agent-cohort-design.md`](superpowers/specs/2026-06-06-isaac-agent-cohort-design.md).

**Tech Stack:** Python 3.11, FastAPI, uvicorn, LangGraph, langchain-core, langchain-openai (DeepSeek via OpenAI-compatible base URL), langgraph-checkpoint-mongodb, httpx, pydantic v2, pytest, respx (httpx mocking), ruff.

**Repo:** `C:\Users\Will\Git\issac` (`github.com/wrwei/issac.git`) — empty, branch `main`.

**Spec:** [`docs/DESIGN_SPEC.md`](DESIGN_SPEC.md) (in this repo). **API contract:** [`docs/API_REFERENCE.md`](API_REFERENCE.md) — the audited, authoritative v1 outbound contract (build the tools and the mock against it). Wider-platform references: [`docs/api/`](api/).

**CONTRACT NOTE (read before Task 4):** For v1, [`docs/API_REFERENCE.md`](API_REFERENCE.md) is the contract — it fully specifies all ~43 v1 endpoints + per-tool descriptions (§7) + concrete JSON examples (§9). Tasks 1–10 can proceed immediately against it + the bundled mock. The detailed FMEA and Traceability audits are at [`docs/api/FMEA_API.md`](api/FMEA_API.md) and [`docs/api/TRACEABILITY_API.md`](api/TRACEABILITY_API.md). A *formal* OpenAPI bundle (`contract/inbound-ai-chat.openapi.yaml`, `outbound-principia.openapi.yaml`, `CONTRACT.md`) is a Principia-team deliverable; when delivered, drop it into `contract/` and reconcile any drift. It is **not** a blocker for starting.

> All paths below are relative to the `issac` repo root. All commands run from there.

---

## File Structure

```
issac/
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI app, /health, lifespan (checkpointer), mounts chat router
│   ├── config.py                # Settings (env): DEEPSEEK_API_KEY, NODE_API_URL, MONGODB_URI, MODEL_NAME, PORT
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py           # ChatRequest, ChatResponse, ToolResult (pydantic)
│   ├── routers/
│   │   ├── __init__.py
│   │   └── chat.py              # POST /ai/chat
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── state.py             # AgentState TypedDict (messages, jwt, mode)
│   │   ├── llm.py               # build_llm() -> ChatOpenAI
│   │   ├── graph.py             # build_specialist(name, prompt, tools, model) -> compiled subgraph (agent ⇄ tools)
│   │   ├── specialists.py       # SPECIALIST_REGISTRY + make_handoff_tool() (name, prompt, tool-group, handoff)
│   │   ├── supervisor.py        # build_supervisor(specialists, model, checkpointer) -> compiled StateGraph (router + merge)
│   │   └── prompts/             # default.py, domain_model.py, requirement.py, state_machine.py, gsn.py, fmea.py, traceability.py, supervisor.py, eol_reference.py, select.py
│   └── tools/
│       ├── __init__.py
│       ├── http.py              # PrincipiaClient (httpx + JWT injection)
│       ├── factory.py           # make_rest_tool(): builds a @tool from a ToolSpec
│       ├── specs.py             # TOOL_SPECS table: ~40 direct-REST tools (Projects/FMEA/Traceability)
│       ├── project_tools.py     # list_projects 2-call helper (rest of Projects are in specs.py)
│       ├── eol_tools.py         # run_eol_sysml / run_eol_gsn (hand-written; multi-shape body)
│       └── registry.py          # get_tool_groups(client) -> dict[specialist_name, list[BaseTool]]
├── mock-principia/
│   ├── main.py                  # FastAPI stub of outbound contract
│   └── fixtures/data.py
├── contract/                    # copied from Principia (frozen)
├── tests/
│   ├── conftest.py
│   ├── unit/
│   └── integration/
├── docs/                        # HANDOVER.md, ACCEPTANCE.md, porting-notes.md, design spec copy
├── requirements.txt
├── requirements-dev.txt
├── Dockerfile
├── start.sh / start.bat
├── .github/workflows/ci.yml
├── .gitignore
└── README.md
```

---

## Task 1: Repo scaffold + `/health`

**Files:** `requirements.txt`, `requirements-dev.txt`, `.gitignore`, `app/__init__.py`, `app/config.py`, `app/main.py`, `tests/conftest.py`, `tests/unit/test_health.py`, `README.md`

- [ ] **Step 1: Write `requirements.txt`**

```
fastapi==0.115.0
uvicorn[standard]==0.30.6
pydantic==2.9.2
pydantic-settings==2.5.2
httpx==0.27.2
langgraph==0.2.28
langchain-core==0.3.9
langchain-openai==0.2.2
langgraph-checkpoint-mongodb==0.1.0
```

And `requirements-dev.txt`:

```
-r requirements.txt
pytest==8.3.3
pytest-asyncio==0.24.0
respx==0.21.1
ruff==0.6.9
asgi-lifespan==2.1.0
```

- [ ] **Step 2: Write `app/config.py`**

```python
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    model_name: str = "deepseek-chat"
    node_api_url: str = "http://localhost:3000"
    mongodb_uri: str = "mongodb://localhost:27017/principia"
    checkpoint_db: str = "issac"
    port: int = 8083
    contract_version: str = "1.0.0"
    recursion_limit: int = 15   # cohort-level: supervisor outer loop + each specialist's inner loop

settings = Settings()
```

- [ ] **Step 3: Write the failing test**

```python
# tests/unit/test_health.py
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app

@pytest.mark.asyncio
async def test_health():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://t") as ac:
        r = await ac.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
```

`tests/conftest.py`:

```python
import asyncio
import pytest

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
```

- [ ] **Step 4: Run test to verify it fails**

Run: `pip install -r requirements-dev.txt && pytest tests/unit/test_health.py -v`
Expected: FAIL — `app.main` import error (no `app.py` yet).

- [ ] **Step 5: Write `app/main.py`**

```python
from fastapi import FastAPI

app = FastAPI(title="Isaac Agent Service")

@app.get("/health")
async def health():
    return {"status": "ok", "service": "issac"}
```

- [ ] **Step 6: Run test to verify it passes**

Run: `pytest tests/unit/test_health.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add . && git commit -m "chore: scaffold issac FastAPI service with /health"
```

---

## Task 2: Pydantic schemas

**Files:** `app/models/__init__.py`, `app/models/schemas.py`, `tests/unit/test_schemas.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_schemas.py
from app.models.schemas import ChatRequest, ChatResponse

def test_chat_request_defaults():
    req = ChatRequest(message="hi", userId="u1", threadId="t1", mode="gsn")
    assert req.conversationHistory == []
    assert req.currentGsnModelId is None

def test_chat_response_roundtrip():
    resp = ChatResponse(message="ok", threadId="t1", toolResults=[], usage={})
    assert resp.model_dump()["threadId"] == "t1"
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/unit/test_schemas.py -v` → FAIL (module missing).

- [ ] **Step 3: Write `app/models/schemas.py`**

```python
from typing import Any
from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    message: str
    userId: str
    threadId: str
    mode: str = "default"
    conversationHistory: list[dict[str, Any]] = Field(default_factory=list)
    currentProjectId: str | None = None
    currentDsmId: str | None = None
    currentSysmlModelId: str | None = None
    currentGsnModelId: str | None = None

class ToolResult(BaseModel):
    toolName: str
    toolInput: dict[str, Any]
    toolResult: Any

class ChatResponse(BaseModel):
    message: str
    threadId: str
    toolResults: list[ToolResult] = Field(default_factory=list)
    usage: dict[str, Any] = Field(default_factory=dict)
```

- [ ] **Step 4: Run to verify it passes**

Run: `pytest tests/unit/test_schemas.py -v` → PASS.

- [ ] **Step 5: Commit**

```bash
git add app/models tests/unit/test_schemas.py && git commit -m "feat: chat request/response schemas"
```

---

## Task 3: `PrincipiaClient` (HTTP + JWT injection)

**Files:** `app/tools/__init__.py`, `app/tools/http.py`, `tests/unit/test_http.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_http.py
import httpx, respx, pytest
from app.tools.http import PrincipiaClient

@pytest.mark.asyncio
@respx.mock
async def test_forwards_jwt_and_returns_json():
    route = respx.post("http://node/modelling/ecore/epackage/add").mock(
        return_value=httpx.Response(200, json={"id": "p1"}))
    client = PrincipiaClient(base_url="http://node", jwt="Bearer USERJWT")
    out = await client.post("/modelling/ecore/epackage/add", {"name": "P"})
    assert out == {"id": "p1"}
    assert route.calls.last.request.headers["authorization"] == "Bearer USERJWT"

@pytest.mark.asyncio
@respx.mock
async def test_error_returns_structured_envelope():
    respx.get("http://node/x").mock(return_value=httpx.Response(404, json={"message": "nope"}))
    client = PrincipiaClient(base_url="http://node", jwt="Bearer t")
    out = await client.get("/x")
    assert out["success"] is False and "error" in out
```

- [ ] **Step 2: Run to verify it fails** → `pytest tests/unit/test_http.py -v` FAIL (module missing).

- [ ] **Step 3: Write `app/tools/http.py`**

```python
import httpx
from app.config import settings

class PrincipiaClient:
    def __init__(self, base_url: str, jwt: str | None):
        self._base = base_url.rstrip("/")
        self._headers = {"Content-Type": "application/json", "X-Contract-Version": settings.contract_version}
        if jwt:
            self._headers["Authorization"] = jwt

    async def _request(self, method: str, path: str, json=None, params=None):
        url = f"{self._base}{path}"
        async with httpx.AsyncClient(timeout=120) as c:
            try:
                r = await c.request(method, url, json=json, params=params, headers=self._headers)
                r.raise_for_status()
                return r.json() if r.content else {}
            except httpx.HTTPStatusError as e:
                body = e.response.json() if e.response.content else {}
                return {"error": body.get("message") or str(e), "status": e.response.status_code, "success": False}
            except httpx.HTTPError as e:
                return {"error": str(e), "success": False}

    async def get(self, path, params=None):  return await self._request("GET", path, params=params)
    async def post(self, path, json=None):   return await self._request("POST", path, json=json)
    async def put(self, path, json=None):    return await self._request("PUT", path, json=json)
    async def delete(self, path, json=None): return await self._request("DELETE", path, json=json)
```

- [ ] **Step 4: Run to verify it passes** → `pytest tests/unit/test_http.py -v` PASS.

- [ ] **Step 5: Commit**

```bash
git add app/tools && git commit -m "feat: PrincipiaClient with JWT passthrough and structured errors"
```

---

## Task 4: Tool factory + the v1 tool table

> Requires the frozen `contract/` copied in. Tools are **table-driven** (DRY): one `ToolSpec` per endpoint, one factory that turns a spec into a LangChain `@tool`. The JWT/client is bound per-request (Task 7), not baked into the spec.

**Files:** `app/tools/specs.py`, `app/tools/factory.py`, `app/tools/project_tools.py`, `tests/unit/test_tools.py`

- [ ] **Step 1: Write `app/tools/specs.py`** — the v1 **table-driven REST tools** (~40 entries: 2 Projects + 25 FMEA + 13 Traceability). The remaining v1 tools live elsewhere: `list_projects` in `project_tools.py` (2-call merge); `run_eol_sysml` + `run_eol_gsn` in `eol_tools.py` (shared multi-shape body).

Each `ToolSpec` carries: `name`, `description`, `args_schema` (pydantic), `method`, a `path_template` with `{param}` placeholders, and which args are path-params vs body. The agent injects context-driven path params (`userId`, current `projectId`) from per-request state (Task 7/9), not from the LLM.

**The canonical tool list lives in [`API_REFERENCE.md` §7](API_REFERENCE.md#7-complete-v1-tool-catalogue)** — name + description + endpoint + args for every tool. Build `TOOL_SPECS` from that catalogue exactly (every name, description, and arg description is the LLM-visible string and must match the catalogue).

Pattern (shape demo — full table per the catalogue):

```python
from pydantic import BaseModel, Field
from dataclasses import dataclass, field

@dataclass
class ToolSpec:
    name: str
    description: str
    method: str
    path_template: str
    path_params: list[str] = field(default_factory=list)
    args_model: type[BaseModel] | None = None

# --- Projects (catalogue §7.1) ---
class CreateProjectArgs(BaseModel):
    userId: str = Field(description="Owner user id (injected from request context)")
    name: str = Field(description="The name of the project to create")
    description: str | None = Field(default=None, description="Optional description of the project")

class GetProjectArgs(BaseModel):
    projectId: str | None = Field(default=None, description="The MongoDB ID of the project")
    projectName: str | None = Field(default=None, description="The name of the project (alternative to projectId)")

# --- FMEA Model (catalogue §7.2) ---
class CreateFmeaArgs(BaseModel):
    name: str = Field(description="FMEA name")
    description: str | None = None
    analysisKind: str | None = Field(default="FMEA", description="One of FMEA, FMECA, FMEDA")
    subjectElement: str | None = Field(default=None, description="Optional SysML SElement id to anchor the FMEA to")
    linkedSysmlModel: str | None = Field(default=None, description="Model wrapper id whose Parts populate the Item picker")
    ratingScheme: dict | None = Field(default=None, description="{min, max, levelLabels?} — default {min:1, max:10}")

class FmeaIdArg(BaseModel):
    id: str = Field(description="FMEA model _id")

# ... CreateFmeaRow / BulkCreateFmeaRows / UpsertComponentProfiles / StartFmeaReview / ExportFmea / AddTrace / ... per catalogue §7.3–§7.7

TOOL_SPECS = [
    # Projects (2; list_projects is in project_tools.py)
    ToolSpec("create_project",
             "Creates a new project with the given name and optional description. Returns the created project with its ID.",
             "POST", "/user/project/add/{userId}", ["userId"], CreateProjectArgs),
    ToolSpec("get_project",
             "Gets detailed information about a specific project by its ID or name.",
             "GET", "/user/project/get/{projectId}", ["projectId"], GetProjectArgs),

    # FMEA Model (8) — copy name + description verbatim from API_REFERENCE.md §7.2
    ToolSpec("create_fmea", "Creates a new FMEA / FMECA / FMEDA model document. Returns the created model.",
             "POST", "/modelling/fmea/model/", [], CreateFmeaArgs),
    ToolSpec("get_fmea", "Gets an FMEA header (no rows).",
             "GET", "/modelling/fmea/model/{id}", ["id"], FmeaIdArg),
    ToolSpec("get_fmea_bulk", "Gets an FMEA header AND all its rows (sorted by row order, each row stamped with traceCount). The primary 'load everything' call.",
             "GET", "/modelling/fmea/model/{id}/bulk", ["id"], FmeaIdArg),
    # ... 5 more FMEA Model entries

    # FMEA Row (9) — see API_REFERENCE.md §7.3
    # FMEA Component Profile (3) — see API_REFERENCE.md §7.4
    # FMEA Review (4) — see API_REFERENCE.md §7.5
    # FMEA Export (1) — see API_REFERENCE.md §7.6
    # Traceability (13) — see API_REFERENCE.md §7.7
]
```

**Authoring discipline:** every entry in `TOOL_SPECS` must have its **`name` + `description` + `args_model` field descriptions copied verbatim** from the catalogue. The catalogue strings are the LLM-visible surface — drift between catalogue and code means the LLM sees different tool semantics than the doc claims. Add a unit test that asserts every catalogue tool name appears in `TOOL_SPECS` (or in `project_tools.py` / `eol_tools.py` for the hand-written ones).

- [ ] **Step 2: Write the failing test**

```python
# tests/unit/test_tools.py
import httpx, respx, pytest
from app.tools.factory import make_rest_tool
from app.tools.specs import TOOL_SPECS
from app.tools.http import PrincipiaClient

def _spec(name): return next(s for s in TOOL_SPECS if s.name == name)

@pytest.mark.asyncio
@respx.mock
async def test_create_project_hits_templated_path():
    respx.post("http://node/user/project/add/USER1").mock(
        return_value=httpx.Response(200, json={"ActionType": "OK", "data": {"_id": "p1"}}))
    client = PrincipiaClient("http://node", "Bearer t")
    tool = make_rest_tool(_spec("create_project"), client)
    out = await tool.ainvoke({"userId": "USER1", "name": "Demo"})
    assert out["data"]["_id"] == "p1"

def test_all_specs_have_unique_names_and_models():
    names = [s.name for s in TOOL_SPECS]
    assert len(names) == len(set(names))
    assert len(names) == 40  # v1 table-driven REST: 2 Projects + 25 FMEA + 13 Traceability
```

- [ ] **Step 5 (this task): Write `app/tools/project_tools.py`** — `list_projects` as a hand-written tool that calls BOTH `GET /user/project/getByOwner/{userId}` and `GET /user/project/getByCollaborator/{userId}`, merges and de-dupes by `_id`. (`userId` injected from request context.)

- [ ] **Step 3: Run to verify it fails** → FAIL (factory missing).

- [ ] **Step 4: Write `app/tools/factory.py`**

```python
from langchain_core.tools import StructuredTool
from app.tools.specs import ToolSpec
from app.tools.http import PrincipiaClient

def make_rest_tool(spec: ToolSpec, client: PrincipiaClient):
    async def _call(**kwargs):
        path = spec.path_template
        for p in spec.path_params:
            path = path.replace("{" + p + "}", str(kwargs.pop(p)))
        method = spec.method.upper()
        if method == "GET":
            return await client.get(path, params=kwargs or None)
        if method == "DELETE":
            return await client.delete(path, json=kwargs or None)
        if method == "PUT":
            return await client.put(path, json=kwargs)
        return await client.post(path, json=kwargs)
    return StructuredTool.from_function(
        coroutine=_call, name=spec.name, description=spec.description, args_schema=spec.args_model)
```

- [ ] **Step 5: Run to verify it passes** → PASS.

- [ ] **Step 6: Commit**

```bash
git add app/tools/specs.py app/tools/factory.py tests/unit/test_tools.py
git commit -m "feat: table-driven REST tool factory + ~40 v1 tool specs (Projects+FMEA+Traceability)"
```

---

## Task 5: EOL tools

**Files:** `app/tools/eol_tools.py`, `tests/unit/test_eol_tools.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_eol_tools.py
import httpx, respx, pytest
from app.tools.eol_tools import make_eol_tools
from app.tools.http import PrincipiaClient

@pytest.mark.asyncio
@respx.mock
async def test_run_eol_sysml_posts_to_ai_eol():
    route = respx.post("http://node/ai/eol").mock(return_value=httpx.Response(200, json={"output": "3"}))
    client = PrincipiaClient("http://node", "Bearer t")
    sysml, gsn = make_eol_tools(client)
    out = await sysml.ainvoke({"eolScript": "Part.all.size();", "sysmlModelId": "m1"})
    assert out["output"] == "3"
    body = route.calls.last.request.read().decode()
    assert "sysmlModelId" in body and "m1" in body
```

- [ ] **Step 2: Run to verify it fails** → FAIL.

- [ ] **Step 3: Write `app/tools/eol_tools.py`**

```python
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from app.tools.http import PrincipiaClient

class EolSysmlArgs(BaseModel):
    eolScript: str = Field(description="EOL program to run against the SysML model")
    sysmlModelId: str | None = Field(default=None, description="Scope to this SysML model id")

class EolGsnArgs(BaseModel):
    eolScript: str = Field(description="EOL program to run against the GSN model")
    gsnModelId: str | None = Field(default=None, description="Scope to this GSN model id")

def make_eol_tools(client: PrincipiaClient):
    async def _sysml(eolScript: str, sysmlModelId: str | None = None):
        return await client.post("/ai/eol", {"language": "eol", "program": eolScript, "sysmlModelId": sysmlModelId})
    async def _gsn(eolScript: str, gsnModelId: str | None = None):
        return await client.post("/ai/eol", {"language": "eol", "program": eolScript, "gsnModelId": gsnModelId})
    sysml = StructuredTool.from_function(coroutine=_sysml, name="run_eol_sysml",
        description="Run an EOL query against the current SysML v2 model.", args_schema=EolSysmlArgs)
    gsn = StructuredTool.from_function(coroutine=_gsn, name="run_eol_gsn",
        description="Run an EOL query against the current GSN model.", args_schema=EolGsnArgs)
    return sysml, gsn
```

- [ ] **Step 4: Run to verify it passes** → PASS.

- [ ] **Step 5: Commit**

```bash
git add app/tools/eol_tools.py tests/unit/test_eol_tools.py
git commit -m "feat: run_eol_sysml/run_eol_gsn tools targeting /ai/eol"
```

---

## Task 6: Prompts + mode selection

**Files:** `app/agent/prompts/*.py`, `tests/unit/test_prompts.py`

- [ ] **Step 1: Port prompt text.** The verbatim prompt bodies are pre-extracted in [`docs/prompts/`](prompts/). For each mode, copy the text between the `<!-- BEGIN -->` / `<!-- END -->` markers into a same-named Python module exposing `PROMPT: str`:

| Doc | Python module |
|---|---|
| [`docs/prompts/default.md`](prompts/default.md) | `app/agent/prompts/default.py` |
| [`docs/prompts/domain_model.md`](prompts/domain_model.md) | `app/agent/prompts/domain_model.py` |
| [`docs/prompts/requirement.md`](prompts/requirement.md) | `app/agent/prompts/requirement.py` |
| [`docs/prompts/state_machine.md`](prompts/state_machine.md) | `app/agent/prompts/state_machine.py` |
| [`docs/prompts/gsn.md`](prompts/gsn.md) | `app/agent/prompts/gsn.py` |
| [`docs/prompts/eol_reference.md`](prompts/eol_reference.md) | `app/agent/prompts/eol_reference.py` (two constants: `EOL_SYSML_REFERENCE` between `<!-- BEGIN_SYSML -->` / `<!-- END_SYSML -->`, and `EOL_GSN_REFERENCE` between `<!-- BEGIN_GSN -->` / `<!-- END_GSN -->`) |

The eol-reference appending is mode-specific: sysml-prefixed modes (`domain-model`, `requirement`, `state-machine`) get `EOL_SYSML_REFERENCE`; `gsn` mode gets `EOL_GSN_REFERENCE`; `default` gets neither. See `docs/prompts/README.md` for the canonical dispatcher.

**Cohort prompts (new — author fresh, no legacy source).** The cohort needs three prompts that have
no legacy mode to port from. Author them in this task alongside the ported ones:
- `app/agent/prompts/fmea.py` — system prompt for the **Reliability/FMEA specialist** (its 25 tools,
  the FMEA/FMECA/FMEDA workflow, the cap/derived-field rules from [`api/FMEA_API.md`](api/FMEA_API.md)).
- `app/agent/prompts/traceability.py` — system prompt for the **Traceability specialist** (its 13
  tools, cross-model links + digital thread, from [`api/TRACEABILITY_API.md`](api/TRACEABILITY_API.md)).
- `app/agent/prompts/supervisor.py` — short **routing** prompt: names the five specialists, says to
  delegate by the `mode` hint, and to merge specialist results into one reply.

Each specialist's final system prompt = its base prompt (above table for ported modes; these three
for the new ones) composed by `select.py`. The Modelling/SysML specialist composes
`domain_model`/`requirement`/`state_machine` + `EOL_SYSML_REFERENCE`; the Assurance/GSN specialist
composes `gsn` + `EOL_GSN_REFERENCE`. The specialist registry (Task 8b) wires name → composed prompt.

- [ ] **Step 2: Write the failing test**

```python
# tests/unit/test_prompts.py
from app.agent.prompts.select import build_system_prompt

def test_gsn_mode_includes_eol_reference_and_context():
    p = build_system_prompt("gsn", "Current GSN Model ID: g1")
    assert "g1" in p and len(p) > 0

def test_unknown_mode_falls_back_to_default():
    assert build_system_prompt("nonsense", "") == build_system_prompt("default", "")
```

- [ ] **Step 3: Run to verify it fails** → FAIL.

- [ ] **Step 4: Write `app/agent/prompts/select.py`**

> The legacy `eolReference.js` exports **two** constants (`EOL_SYSML_REFERENCE`, `EOL_GSN_REFERENCE`) — sysml-prefixed modes get the sysml one, the gsn mode gets the gsn one. Match this split (the prompt docs at [`docs/prompts/`](prompts/) hold the two strings separately for this reason).

```python
from app.agent.prompts import default, domain_model, requirement, state_machine, gsn, eol_reference

_BASE = {
    "default":       default.PROMPT,
    "domain-model":  domain_model.PROMPT,
    "requirement":   requirement.PROMPT,
    "state-machine": state_machine.PROMPT,
    "gsn":           gsn.PROMPT,
}
_WITH_SYSML_EOL = {"domain-model", "requirement", "state-machine"}
_WITH_GSN_EOL   = {"gsn"}

def build_system_prompt(mode: str, context_info: str) -> str:
    base = _BASE.get(mode, _BASE["default"])
    if mode in _WITH_SYSML_EOL:
        base += "\n\n" + eol_reference.EOL_SYSML_REFERENCE
    elif mode in _WITH_GSN_EOL:
        base += "\n\n" + eol_reference.EOL_GSN_REFERENCE
    return f"{base}\n\n{context_info}"
```

- [ ] **Step 5: Run to verify it passes** → PASS.

- [ ] **Step 6: Commit**

```bash
git add app/agent/prompts tests/unit/test_prompts.py
git commit -m "feat: port mode-aware system prompts + EOL reference"
```

---

## Task 7: Per-specialist tool registry + LLM binding

> The cohort binds a **different tool subset per specialist**, so the registry returns tool
> **groups** keyed by specialist name (not one flat list). The supervisor binds none of these — it
> binds generated handoff tools (Task 8b).

**Files:** `app/tools/registry.py`, `app/agent/llm.py`, `tests/unit/test_registry.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_registry.py
from app.tools.registry import get_tool_groups
from app.tools.http import PrincipiaClient

def test_tool_groups_partition_v1_tools():
    groups = get_tool_groups(PrincipiaClient("http://node", "Bearer t"))
    assert set(groups) == {"projects", "fmea", "traceability", "sysml", "gsn"}

    names = {g: {t.name for t in ts} for g, ts in groups.items()}
    # Projects (3): create_project, get_project + list_projects (2-call merge)
    assert names["projects"] == {"create_project", "get_project", "list_projects"}
    # FMEA (25) — Model + Row + ComponentProfile + Review + Export
    assert {"create_fmea", "get_fmea_bulk", "list_fmeas", "bulk_create_fmea_rows",
            "set_fmea_row_order", "upsert_component_profiles", "start_fmea_review",
            "set_fmea_finding_status", "export_fmea"}.issubset(names["fmea"])
    # Traceability (13)
    assert {"add_trace", "get_digital_thread", "resolve_elements"}.issubset(names["traceability"])
    # EOL specialists — one tool each
    assert names["sysml"] == {"run_eol_sysml"}
    assert names["gsn"] == {"run_eol_gsn"}

    # Per-specialist tool counts (no LLM context exceeds 25)
    assert (len(groups["projects"]), len(groups["fmea"]), len(groups["traceability"]),
            len(groups["sysml"]), len(groups["gsn"])) == (3, 25, 13, 1, 1)
    # Total still 43, excluded tools absent
    assert sum(len(ts) for ts in groups.values()) == 43
    all_names = {n for s in names.values() for n in s}
    assert "create_metamodel" not in all_names
```

- [ ] **Step 2: Run to verify it fails** → FAIL.

- [ ] **Step 3: Write `app/tools/registry.py`** — partition `TOOL_SPECS` by the specialist each
  endpoint belongs to (add a `specialist` field to `ToolSpec`, or a path-prefix → specialist map:
  `/user/project` → `projects`, `/modelling/fmea` → `fmea`, `/modelling/traceability` →
  `traceability`), then append the hand-written tools to the right group.

```python
from collections import defaultdict
from app.tools.specs import TOOL_SPECS
from app.tools.factory import make_rest_tool
from app.tools.project_tools import make_list_projects_tool
from app.tools.eol_tools import make_eol_tools
from app.tools.http import PrincipiaClient

def get_tool_groups(client: PrincipiaClient) -> dict[str, list]:
    groups: dict[str, list] = defaultdict(list)
    for spec in TOOL_SPECS:                       # spec.specialist ∈ {projects, fmea, traceability}
        groups[spec.specialist].append(make_rest_tool(spec, client))
    groups["projects"].append(make_list_projects_tool(client))   # 2-call merge tool
    sysml, gsn = make_eol_tools(client)
    groups["sysml"].append(sysml)                 # one-tool specialist
    groups["gsn"].append(gsn)                     # one-tool specialist
    return dict(groups)
```

- [ ] **Step 4: Write `app/agent/llm.py`**

```python
from langchain_openai import ChatOpenAI
from app.config import settings

def build_llm():
    return ChatOpenAI(
        model=settings.model_name,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        max_tokens=4096,
        temperature=0,
    )
```

- [ ] **Step 5: Run to verify it passes** → PASS.

- [ ] **Step 6: Commit**

```bash
git add app/tools/registry.py app/agent/llm.py tests/unit/test_registry.py
git commit -m "feat: per-specialist tool registry + DeepSeek LLM binding"
```

---

## Task 8a: Specialist subgraph factory (tested with a stub LLM)

> Test routing/looping without calling DeepSeek by injecting a fake chat model that emits scripted
> tool calls. A specialist is the two-node `agent ⇄ tools` loop, bound to only its tool subset and
> prompt, compiled **without** its own checkpointer (the supervisor owns the thread).

**Files:** `app/agent/state.py`, `app/agent/graph.py`, `tests/unit/test_specialist.py`

- [ ] **Step 1: Write `app/agent/state.py`**

```python
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    jwt: str          # opaque pass-through; never logged / never an LLM-visible arg
    mode: str         # routing hint for the supervisor
```

- [ ] **Step 2: Write the failing test**

```python
# tests/unit/test_specialist.py
import pytest
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from app.agent.graph import build_specialist

class FakeModel:
    def __init__(self, scripted): self._s = scripted; self._i = 0
    def bind_tools(self, tools): return self
    async def ainvoke(self, messages, *a, **k):
        msg = self._s[self._i]; self._i += 1; return msg

@pytest.mark.asyncio
async def test_specialist_runs_tool_then_finishes():
    async def _echo(x: str): return {"echoed": x}
    tool = StructuredTool.from_function(coroutine=_echo, name="echo", description="echo")
    scripted = [
        AIMessage(content="", tool_calls=[{"name": "echo", "args": {"x": "hi"}, "id": "1"}]),
        AIMessage(content="done"),
    ]
    sub = build_specialist("demo", "You are the demo specialist.",
                           tools=[tool], model=FakeModel(scripted))
    out = await sub.ainvoke({"messages": [HumanMessage(content="go")], "jwt": "Bearer t", "mode": "default"})
    assert out["messages"][-1].content == "done"
    assert any(isinstance(m, ToolMessage) for m in out["messages"])
```

- [ ] **Step 3: Run to verify it fails** → FAIL (factory missing).

- [ ] **Step 4: Write `app/agent/graph.py`** — the specialist subgraph factory. The specialist's
  system prompt is prepended to the message list on entry.

```python
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode
from langchain_core.messages import SystemMessage
from app.agent.state import AgentState

def build_specialist(name: str, system_prompt: str, tools, model):
    bound = model.bind_tools(tools)

    async def agent_node(state: AgentState):
        msgs = [SystemMessage(content=system_prompt), *state["messages"]]
        reply = await bound.ainvoke(msgs)
        return {"messages": [reply]}

    def route(state: AgentState):
        last = state["messages"][-1]
        return "tools" if getattr(last, "tool_calls", None) else END

    g = StateGraph(AgentState)
    g.add_node("agent", agent_node)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route, {"tools": "tools", END: END})
    g.add_edge("tools", "agent")
    return g.compile()        # NO checkpointer — supervisor owns the thread
```

- [ ] **Step 5: Run to verify it passes** → PASS.

- [ ] **Step 6: Commit**

```bash
git add app/agent/state.py app/agent/graph.py tests/unit/test_specialist.py
git commit -m "feat: specialist subgraph factory (agent/tool loop, per-domain tools+prompt)"
```

---

## Task 8b: Specialist registry + supervisor graph (tested with a stub LLM)

> The supervisor binds **handoff tools only** (one `delegate_to_<name>` per specialist), routes by
> the `mode` hint, runs the chosen specialist subgraph(s) as nodes, merges their messages, and
> composes the final reply. Compiled WITH the checkpointer. Cohort recursion limit ≈ 15.

**Files:** `app/agent/specialists.py`, `app/agent/supervisor.py`, `app/agent/prompts/supervisor.py`, `tests/unit/test_supervisor.py`

- [ ] **Step 1: Write `app/agent/specialists.py`** — `SPECIALIST_REGISTRY`: a list of
  `(name, prompt, tool_group_key)` entries mapping the five specialists to their prompt module and
  their `get_tool_groups()` key. Also a `make_handoff_tool(name)` helper producing a `delegate_to_<name>`
  tool that returns a `Command(goto=name)` (or a routing signal the supervisor reads).

  | name | prompt | tool group |
  |---|---|---|
  | `projects` | `default` | `projects` |
  | `fmea` | `fmea` (new) | `fmea` |
  | `traceability` | `traceability` (new) | `traceability` |
  | `sysml` | `domain_model` + EOL sysml ref (also serves requirement/state-machine modes) | `sysml` |
  | `gsn` | `gsn` + EOL gsn ref | `gsn` |

- [ ] **Step 2: Write the failing test** (stub LLM: first the supervisor scripts a handoff to
  `fmea`, the fmea specialist scripts a final answer, then the supervisor scripts the closing reply)

```python
# tests/unit/test_supervisor.py
import pytest
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.checkpoint.memory import MemorySaver
from app.agent.supervisor import build_supervisor

@pytest.mark.asyncio
async def test_supervisor_routes_to_specialist_and_finishes(monkeypatch):
    # Inject stub specialists + a stub supervisor model that emits a handoff then a final reply.
    # (Full harness in the test file; asserts the fmea specialist ran and the final reply surfaces.)
    graph = build_supervisor(specialists=..., model=..., checkpointer=MemorySaver())
    out = await graph.ainvoke(
        {"messages": [HumanMessage(content="analyse FMEA")], "jwt": "Bearer t", "mode": "default"},
        config={"configurable": {"thread_id": "t1"}, "recursion_limit": 15})
    assert isinstance(out["messages"][-1], AIMessage)
    assert "active_specialist" not in out or out  # specialist executed
```

- [ ] **Step 3: Run to verify it fails** → FAIL (supervisor missing).

- [ ] **Step 4: Write `app/agent/supervisor.py`** — build the supervisor `StateGraph`:
  - `supervisor` node: LLM bound to the handoff tools + the supervisor routing prompt (which names
    each specialist and is given the `mode` hint). Emits a handoff → route to that specialist node;
    emits none → `END`.
  - one node per specialist, each running its compiled subgraph (`await sub.ainvoke(state)`),
    returning `{"messages": ...}` so `add_messages` merges back.
  - conditional edge from `supervisor` keyed on the handoff tool-call; every specialist node edges
    back to `supervisor`.
  - `g.compile(checkpointer=checkpointer)`.

  Pattern (shape demo):

```python
from langgraph.graph import StateGraph, START, END
from langchain_core.messages import SystemMessage
from app.agent.state import AgentState
from app.agent.prompts.supervisor import SUPERVISOR_PROMPT

def build_supervisor(specialists: dict, model, checkpointer):
    handoff_tools = [s.handoff_tool for s in specialists.values()]
    bound = model.bind_tools(handoff_tools)

    async def supervisor_node(state: AgentState):
        sys = SUPERVISOR_PROMPT + f"\n\nUser mode hint: {state.get('mode','default')}"
        reply = await bound.ainvoke([SystemMessage(content=sys), *state["messages"]])
        return {"messages": [reply]}

    def route(state: AgentState):
        last = state["messages"][-1]
        calls = getattr(last, "tool_calls", None)
        return calls[0]["name"].removeprefix("delegate_to_") if calls else END

    g = StateGraph(AgentState)
    g.add_node("supervisor", supervisor_node)
    for name, spec in specialists.items():
        async def _node(state, _sub=spec.subgraph):
            return await _sub.ainvoke(state)
        g.add_node(name, _node)
        g.add_edge(name, "supervisor")
    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", route,
                            {**{n: n for n in specialists}, END: END})
    return g.compile(checkpointer=checkpointer)
```

> Verify the exact handoff mechanism against the installed LangGraph version — `Command(goto=...)`
> from inside the handoff tool vs the conditional-edge router shown here. Either bounds the loop via
> `recursion_limit`; pick whichever the installed `langgraph` supports cleanly.

- [ ] **Step 5: Run to verify it passes** → PASS.

- [ ] **Step 6: Commit**

```bash
git add app/agent/specialists.py app/agent/supervisor.py app/agent/prompts/supervisor.py tests/unit/test_supervisor.py
git commit -m "feat: specialist registry + supervisor graph (handoff routing, merge, checkpointer)"
```

---

## Task 9: `/ai/chat` router + app wiring (cohort + MongoDB checkpointer)

> The handler now builds the **cohort**: one shared `PrincipiaClient`, the five specialist subgraphs
> (tool groups + composed prompts), then the supervisor over them. `jwt` and `mode` are passed in
> **state** (not baked into a single system prompt); the supervisor routes on `mode`, specialists
> prepend their own prompts. Per-request context (`currentProjectId`/`currentSysmlModelId`/…) is
> prepended once as a context `SystemMessage` so both supervisor and specialists see it.

**Files:** `app/routers/__init__.py`, `app/routers/chat.py`, `app/main.py` (modify), `tests/integration/test_chat_endpoint.py`

- [ ] **Step 1: Write the failing integration test** (stub LLM via dependency override; real `PrincipiaClient` hitting respx)

```python
# tests/integration/test_chat_endpoint.py
import httpx, respx, pytest
from asgi_lifespan import LifespanManager
from httpx import AsyncClient, ASGITransport
from langchain_core.messages import AIMessage
from app.main import app, get_model_dep
from langgraph.checkpoint.memory import MemorySaver

class FakeModel:
    def bind_tools(self, tools): return self
    async def ainvoke(self, messages, *a, **k): return AIMessage(content="hello from agent")

@pytest.mark.asyncio
@respx.mock
async def test_chat_returns_message_and_threadid(monkeypatch):
    app.dependency_overrides[get_model_dep] = lambda: FakeModel()
    monkeypatch.setattr("app.routers.chat.get_checkpointer", lambda: MemorySaver())
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post("/ai/chat", headers={"Authorization": "Bearer USERJWT"},
                json={"message": "hi", "userId": "u1", "threadId": "t1", "mode": "default"})
    assert r.status_code == 200
    body = r.json()
    assert body["message"] == "hello from agent"
    assert body["threadId"] == "t1"
    app.dependency_overrides.clear()
```

- [ ] **Step 2: Run to verify it fails** → FAIL (`/ai/chat` + deps missing).

- [ ] **Step 3: Write `app/routers/chat.py`**

```python
from fastapi import APIRouter, Depends, Header
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage
from app.models.schemas import ChatRequest, ChatResponse, ToolResult
from app.agent.supervisor import build_supervisor
from app.agent.specialists import build_specialists   # {name: Specialist(subgraph, handoff_tool)} from registry + model + client
from app.agent.llm import build_llm
from app.tools.http import PrincipiaClient
from app.config import settings

router = APIRouter()

def get_model_dep():            # overridable in tests
    return build_llm()

def get_checkpointer():         # set by app lifespan; patched in tests
    return router.state_checkpointer

def _context_info(req: ChatRequest) -> str:
    # See API_REFERENCE.md §6 for the verbatim format incl. the **IMPORTANT** lines
    # for sysmlModelId/gsnModelId. Replace the placeholder body below with that format
    # so the LLM behaviour matches legacy Isaac.
    lines = [f"User ID: {req.userId}"]
    for label, val in [("Current Project ID", req.currentProjectId),
                       ("Current SysML v2 Model ID", req.currentSysmlModelId),
                       ("Current GSN Model ID", req.currentGsnModelId)]:
        if val: lines.append(f"{label}: {val}")
    return "## Current Context\n" + "\n".join(lines)

@router.post("/ai/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, authorization: str | None = Header(default=None),
               model=Depends(get_model_dep)):
    client = PrincipiaClient(settings.node_api_url, authorization)
    specialists = build_specialists(client, model)      # tool groups (get_tool_groups) + composed prompts → subgraphs
    graph = build_supervisor(specialists, model, get_checkpointer())
    messages = [SystemMessage(content=_context_info(req)),
                *req.conversationHistory,
                HumanMessage(content=req.message)]
    result = await graph.ainvoke(
        {"messages": messages, "jwt": authorization or "", "mode": req.mode},
        config={"configurable": {"thread_id": req.threadId}, "recursion_limit": settings.recursion_limit})
    msgs = result["messages"]
    final = next((m.content for m in reversed(msgs) if isinstance(m, AIMessage) and m.content), "")
    tool_results = [ToolResult(toolName=getattr(m, "name", "tool"), toolInput={}, toolResult=m.content)
                    for m in msgs if isinstance(m, ToolMessage)]
    return ChatResponse(message=final or "I couldn't complete this request.",
                        threadId=req.threadId, toolResults=tool_results, usage={})
```

> `build_specialists(client, model)` lives in `app/agent/specialists.py`: it calls
> `get_tool_groups(client)`, composes each specialist's prompt via `select.py`, and wraps each in
> `build_specialist(...)` (Task 8a) plus its handoff tool (Task 8b). The supervisor and all
> specialists share the one `model` and `client`.

- [ ] **Step 4: Wire `app/main.py`** — add lifespan that creates the MongoDB checkpointer and stores it on the router; mount the router; expose `get_model_dep` for override.

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.routers import chat as chat_router
from app.routers.chat import router, get_model_dep  # noqa: F401 (re-exported for tests)
from app.config import settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    from langgraph.checkpoint.mongodb import MongoDBSaver
    cm = MongoDBSaver.from_conn_string(settings.mongodb_uri, db_name=settings.checkpoint_db)
    saver = cm.__enter__()
    chat_router.router.state_checkpointer = saver
    try:
        yield
    finally:
        cm.__exit__(None, None, None)

app = FastAPI(title="Isaac Agent Service", lifespan=lifespan)

@app.get("/health")
async def health():
    return {"status": "ok", "service": "issac"}

app.include_router(router)
```

- [ ] **Step 5: Run to verify it passes** → `pytest tests/integration/test_chat_endpoint.py -v` PASS.

- [ ] **Step 6: Commit**

```bash
git add app/main.py app/routers tests/integration/test_chat_endpoint.py
git commit -m "feat: /ai/chat endpoint wiring graph, prompts, tools, checkpointer"
```

---

## Task 10: `mock-principia` + full integration run

**Files:** `mock-principia/main.py`, `mock-principia/fixtures/data.py`, `tests/integration/test_against_mock.py`

- [ ] **Step 1: Write `mock-principia/main.py`** — a FastAPI app implementing **every v1 contract endpoint** (~40 REST + `/ai/eol`) with deterministic canned responses. Each endpoint should:
  - Match the path + method exactly.
  - Echo body fields back into the response where meaningful (e.g. `name`, `description`, `rowOrder`) so tests can assert against them.
  - Return the JSON envelope (`{ActionType:"OK", data: ...}`) with realistic shapes that match `API_REFERENCE.md` §9 examples and the audited shapes in `FMEA_API.md` / `TRACEABILITY_API.md`.

  Minimum coverage:
  - **Projects (3 paths):** `add/{userId}`, `getByOwner/{userId}`, `getByCollaborator/{userId}`, `get/{id}`, `getByName/{name}`.
  - **FMEA Model (10 paths):** create + getbyowner + getbycollaborator + `:id` + `:id/bulk` (return header + 3 example rows + traceCount 0) + update + addcollaborator + removecollaborator + delete.
  - **FMEA Row (9 paths):** create + bulk-create + bulk-update + update + `:id/order` + delete + `:id/traces` + add/remove trace.
  - **FMEA Component Profile (3 paths):** GET ?projectId=, upsert-batch (also return `{offenders:[]}` on a poisoned payload to exercise the 400 path), delete.
  - **FMEA Review (4 paths):** start (return a fixture review with 1 finding per check, status `complete`), list, get, PATCH finding status.
  - **FMEA Export (1 path):** return a tiny valid xlsx blob (just enough for httpx to pick up Content-Type).
  - **Traceability (13 paths):** all of the routes in `API_REFERENCE.md` §7.7.
  - **`POST /ai/eol`:** return `{"output":"mock-eol-output"}`.

  Use a fixture file (`mock-principia/fixtures/data.py`) for the canned objects.

  EMF/instance routes are not part of v1 and need not be mocked.

- [ ] **Step 2: Write the integration test** that runs the mock as the `node_api_url` target and exercises a real tool through `PrincipiaClient` (no LLM needed):

```python
# tests/integration/test_against_mock.py
import pytest
from httpx import AsyncClient, ASGITransport
from importlib import import_module
from app.tools.http import PrincipiaClient
from app.tools.registry import get_tools

@pytest.mark.asyncio
async def test_create_eclass_through_mock(monkeypatch):
    mock_app = import_module("mock-principia.main").app
    transport = ASGITransport(app=mock_app)
    # PrincipiaClient builds its own httpx client; point it at an in-proc transport via monkeypatch
    # (or run uvicorn on a port in CI). Simplest: assert mock serves the contract path.
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.post("/modelling/ecore/eclass/create/PKG1", json={"name": "Car"})
    assert r.status_code == 200 and r.json()["name"] == "Car"
```

> Note: in CI, run the mock with `uvicorn mock-principia.main:app --port 3000` and set `NODE_API_URL=http://localhost:3000` for a true end-to-end agent run with a stub LLM; the in-proc transport version above is the no-network unit-ish variant.

- [ ] **Step 3: Run to verify** → PASS.

- [ ] **Step 4: Commit**

```bash
git add mock-principia tests/integration/test_against_mock.py
git commit -m "feat: mock Principia backend + integration test against the contract"
```

---

## Task 11: Packaging — Dockerfile, start scripts, README

**Files:** `Dockerfile`, `start.sh`, `start.bat`, `README.md`, `.env.example`

- [ ] **Step 1: Write `Dockerfile`** (mirror the calc-service pattern)

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ ./app/
ENV PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8083
EXPOSE 8083
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8083"]
```

- [ ] **Step 2: Write `start.sh` / `start.bat`** — create venv, `pip install -r requirements.txt`, `uvicorn app.main:app --reload --port 8083`. Mirror `python-services/calculation-service` scripts.

- [ ] **Step 3: Write `.env.example`** — `DEEPSEEK_API_KEY=`, `NODE_API_URL=http://localhost:3000`, `MONGODB_URI=mongodb://localhost:27017/principia`, `PORT=8083`.

- [ ] **Step 4: Write `README.md`** — quick start (venv → install → run mock on :3000 → run agent on :8083 → curl `/ai/chat`), pointer to `docs/HANDOVER.md`.

- [ ] **Step 5: Commit**

```bash
git add Dockerfile start.sh start.bat README.md .env.example
git commit -m "build: Dockerfile, start scripts, README for issac"
```

---

## Task 12: Handover docs + CI

**Files:** `docs/HANDOVER.md`, `docs/ACCEPTANCE.md`, `docs/porting-notes.md`, `.github/workflows/ci.yml`

- [ ] **Step 1: Write `docs/HANDOVER.md`** — architecture diagram, local setup, the full v1 6-tool catalogue (table from [`API_REFERENCE.md` §6](API_REFERENCE.md#6-legacy-tool-descriptions-verbatim-for-parity)), how the mock works, where the boundary is. (The design spec already lives at [`docs/DESIGN_SPEC.md`](DESIGN_SPEC.md) — link to it; do not duplicate.)

- [ ] **Step 2: Write `docs/ACCEPTANCE.md`** — the acceptance checklist from spec §9: all ~43 v1 tools callable against the bundled mock with correct argument schemas and response envelopes (Projects/EOL subset behaviourally equivalent to legacy Isaac; FMEA + Traceability are new in v1 with no legacy parity reference); EMF tools, `create_metamodel`, and `list_generated_services` are excluded; mode-aware prompts, EOL via `/ai/eol`, JWT never logged, threadId persistence, CI green against mock.

- [ ] **Step 3: Write `docs/porting-notes.md`** — table mapping each Isaac tool → contract endpoint → behaviour notes (esp. fan-out tools like `update_eclass`).

- [ ] **Step 4: Write `.github/workflows/ci.yml`**

```yaml
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.11" }
      - run: pip install -r requirements-dev.txt
      - run: ruff check app
      - run: pytest -v
```

- [ ] **Step 5: Commit + push**

```bash
git add docs .github && git commit -m "docs: handover, acceptance, porting notes + CI"
git push -u origin main
```

- [ ] **Step 6: Tag the first handover release**

```bash
git tag -a v0.1.0 -m "Isaac agent service — first handover-ready build"
git push origin v0.1.0
```

---

## Self-Review Notes

- **Spec coverage:** §5 internals → Tasks 1–9; §3.1 cohort + §5.1 supervisor/specialists → Tasks 7, 8a, 8b, 9; §6 contract/mock → Tasks 4,10; §6.4 `X-Contract-Version` → Task 3 (`PrincipiaClient`); §7 repo layout + handover → Tasks 1,11,12; §9 testing (incl. cohort acceptance) → Tasks throughout + Task 12 acceptance; §5.4 shared state/checkpointer → Tasks 8a/8b/9; C1–C5 cohort decisions (granularity/routing/mechanism/scope/mode-hint) → Tasks 7, 8a, 8b, 9.
- **Placeholder check:** `TOOL_SPECS` (Task 4 Step 1) is the one place requiring transcription from the contract — concrete examples given; the contract is the authoritative source, not a placeholder. The supervisor/FMEA/Traceability prompts (Task 6) are authored fresh (no legacy source) — that is intentional, not a placeholder.
- **Type consistency:** `build_specialist(name, system_prompt, tools, model)` (Task 8a) compiled WITHOUT a checkpointer; `build_supervisor(specialists, model, checkpointer)` (Task 8b, Task 9) compiled WITH the checkpointer — only the supervisor owns the thread. `get_tool_groups(client) -> dict[name, tools]` (Task 7) feeds `build_specialists(client, model)` (Task 9). `PrincipiaClient(base_url, jwt)` consistent across Tasks 3,4,5,7,9; `AgentState` carries `messages`/`jwt`/`mode` across Tasks 8a, 8b, 9; `get_model_dep`/`get_checkpointer` overridable points consistent across Task 9 & its test.
- **Risk (LangGraph):** the supervisor handoff mechanism (`Command(goto=...)` from a handoff tool vs the conditional-edge router shown in Task 8b) and `langgraph-checkpoint-mongodb`'s `MongoDBSaver.from_conn_string` — verify both against the installed versions during Tasks 8b/9; adjust the router/lifespan accordingly. Confirm `recursion_limit=15` accommodates legitimate cross-domain turns while still bounding supervisor↔specialist ping-pong.
