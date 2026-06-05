# Isaac Agent Service (`issac` repo) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a standalone Python/FastAPI agent service ("Isaac") on LangGraph, develop and test entirely against a vendored mock of Principia, and expose `POST /ai/chat`. **v1 scope = 6 tools:** `create_project`, `get_project`, `create_metamodel` (table-driven, `specs.py`) + `list_projects` (2-call helper, `project_tools.py`) + `run_eol_sysml`, `run_eol_gsn` (`eol_tools.py`). ⛔ **EMF/Ecore tools (metamodel CRUD, EMF instances, codegen) are DEFERRED** — subject to change; see `docs/api/_deferred/EMF_API.md`. `list_generated_services` dropped.

**Architecture:** FastAPI app → `POST /ai/chat` → a LangGraph two-node agent loop (agent ⇄ tools) compiled with a MongoDB checkpointer. Tools call Principia **only** over HTTP via a `PrincipiaClient` that forwards the user's JWT. A bundled `mock-principia/` FastAPI app implements the outbound contract so the repo builds/tests with no Principia, MongoDB, or Java dependency.

**Tech Stack:** Python 3.11, FastAPI, uvicorn, LangGraph, langchain-core, langchain-openai (DeepSeek via OpenAI-compatible base URL), langgraph-checkpoint-mongodb, httpx, pydantic v2, pytest, respx (httpx mocking), ruff.

**Repo:** `C:\Users\Will\Git\issac` (`github.com/wrwei/issac.git`) — empty, branch `main`.

**Spec:** [`docs/DESIGN_SPEC.md`](DESIGN_SPEC.md) (in this repo). **API contract:** [`docs/API_REFERENCE.md`](API_REFERENCE.md) — the audited, authoritative v1 outbound contract (build the tools and the mock against it). Wider-platform references: [`docs/api/`](api/).

**CONTRACT NOTE (read before Task 4):** For v1, [`docs/API_REFERENCE.md`](API_REFERENCE.md) is the contract — it fully specifies the 6 v1 endpoints, so Tasks 1–10 can proceed immediately against it + the bundled mock. A *formal* OpenAPI bundle (`contract/inbound-ai-chat.openapi.yaml`, `outbound-principia.openapi.yaml`, `CONTRACT.md`) is a Principia-team deliverable; when delivered, drop it into `contract/` and reconcile any drift with `API_REFERENCE.md`. It is **not** a blocker for starting.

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
│   │   ├── state.py             # AgentState TypedDict
│   │   ├── llm.py               # build_llm() -> ChatOpenAI bound to tools
│   │   ├── graph.py             # build_graph(checkpointer) -> compiled StateGraph
│   │   └── prompts/             # default.py, domain_model.py, requirement.py, state_machine.py, gsn.py, eol_reference.py, select.py
│   └── tools/
│       ├── __init__.py
│       ├── http.py              # PrincipiaClient (httpx + JWT injection)
│       ├── factory.py           # make_rest_tool(): builds a @tool from a ToolSpec
│       ├── specs.py             # TOOL_SPECS: the 27-tool table (name, endpoint, args)
│       ├── eol_tools.py         # run_eol_sysml / run_eol_gsn
│       └── registry.py          # get_tools(mode) -> list[BaseTool]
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
    recursion_limit: int = 10
    # Instance-CRUD "door": configurable so it can re-point at a future stable Node
    # endpoint without code changes. Default = the generated dynamic-route pattern.
    # Placeholders: {ePackageId}, {eClassName} (lowercased by the tool), {id} (omitted for create/list).
    instance_route_template: str = "/api/epackage/{ePackageId}/{eClassName}/{id}"
    instance_crud_enabled: bool = False  # EMF deferred in v1 — keep OFF until the Ecore backend stabilizes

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
    currentEPackageId: str | None = None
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

> ⛔ **EMF is deferred.** The Ecore metamodel / EMF-instance / codegen tools are **out of v1 scope** (the backend is subject to change) — do NOT add them to `specs.py`. Their audited detail is preserved in `issac/docs/api/_deferred/EMF_API.md` for later.
>
> Requires the frozen `contract/` copied in. Tools are **table-driven** (DRY): one `ToolSpec` per tool, one factory that turns a spec into a LangChain `@tool`. The JWT/client is bound per-request (Task 7), not baked into the spec.

**Files:** `app/tools/specs.py`, `app/tools/factory.py`, `app/tools/project_tools.py`, `tests/unit/test_tools.py`

- [ ] **Step 1: Write `app/tools/specs.py`** — the v1 **table-driven REST tools** (3): `create_project`, `get_project`, `create_metamodel`. (`list_projects` needs two calls + merge, so it lives in `project_tools.py` as a hand-written tool — Step 5 below; the 2 EOL tools are in `eol_tools.py`.) Each `ToolSpec` carries: `name`, `description`, `args_schema` (pydantic), `method`, a `path_template` with `{param}` placeholders, and which args are path-params vs body. The agent injects `userId` into path params from per-request state (Task 7/9), not from the LLM.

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

class CreateProjectArgs(BaseModel):
    userId: str = Field(description="Owner user id (injected from request context)")
    name: str = Field(description="Project name")
    description: str | None = Field(default=None)

class GetProjectArgs(BaseModel):
    id: str = Field(description="Project id")

class CreateMetamodelArgs(BaseModel):
    projectId: str = Field(description="Project id to attach the metamodel to")
    name: str
    type: int = Field(description="0=Ecore, 1=SysML v2, 2=UML 2.0")
    description: str | None = None

TOOL_SPECS = [
    ToolSpec("create_project", "Create a project owned by the user.", "POST",
             "/user/project/add/{userId}", ["userId"], CreateProjectArgs),
    ToolSpec("get_project", "Get a project by id.", "GET",
             "/user/project/get/{id}", ["id"], GetProjectArgs),
    ToolSpec("create_metamodel", "Create a metamodel and attach it to a project.", "POST",
             "/user/project/metamodel/add/{projectId}", ["projectId"], CreateMetamodelArgs),
]
```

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
    assert len(names) >= 3  # v1 table-driven REST tools (EMF deferred; list_projects + EOL are separate)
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
git commit -m "feat: table-driven REST tool factory + 27-tool specs"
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

## Task 5a: Instance-CRUD tools via a configurable route template (the "door") — ⛔ DEFERRED (EMF)

> **DEFERRED — do NOT implement in v1.** Instance CRUD is part of the EMF/Ecore surface, which is excluded from v1 (subject to change). This task is retained as the blueprint for when EMF is re-activated: build the 5 tools against a **config-driven URL template** (`settings.instance_route_template`) so a future stable backend endpoint can be swapped in via one env var. The `{eClassName}` placeholder is lowercased; `{id}` is dropped for create/list. **Skip this task for v1**; `instance_crud_enabled` defaults can be left off until EMF returns.

**Files:** `app/tools/instance_tools.py`, `tests/unit/test_instance_tools.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_instance_tools.py
import httpx, respx, pytest
from app.tools.instance_tools import make_instance_tools
from app.tools.http import PrincipiaClient

@pytest.mark.asyncio
@respx.mock
async def test_create_instance_uses_template_and_lowercases_classname():
    respx.post("http://node/api/epackage/PKG1/sensor/").mock(
        return_value=httpx.Response(200, json={"ActionType": "OK", "data": {"id": "i1"}}))
    client = PrincipiaClient("http://node", "Bearer t")
    tools = {t.name: t for t in make_instance_tools(client)}
    out = await tools["create_instance"].ainvoke(
        {"ePackageId": "PKG1", "eClassName": "Sensor", "data": {"name": "S1"}})
    assert out["data"]["id"] == "i1"

@pytest.mark.asyncio
@respx.mock
async def test_get_instance_fills_id():
    respx.get("http://node/api/epackage/PKG1/sensor/i1").mock(
        return_value=httpx.Response(200, json={"ActionType": "OK", "data": {"id": "i1"}}))
    client = PrincipiaClient("http://node", "Bearer t")
    tools = {t.name: t for t in make_instance_tools(client)}
    out = await tools["get_instance"].ainvoke(
        {"ePackageId": "PKG1", "eClassName": "Sensor", "instanceId": "i1"})
    assert out["data"]["id"] == "i1"
```

- [ ] **Step 2: Run to verify it fails** → FAIL (module missing).

- [ ] **Step 3: Write `app/tools/instance_tools.py`**

```python
from typing import Any
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from app.tools.http import PrincipiaClient
from app.config import settings

def _build_path(e_package_id: str, e_class_name: str, instance_id: str | None) -> str:
    path = settings.instance_route_template
    path = path.replace("{ePackageId}", e_package_id)
    path = path.replace("{eClassName}", e_class_name.lower())
    if "{id}" in path:
        path = path.replace("{id}", instance_id or "")
    return path.rstrip("/") + ("/" if instance_id is None else "")

class CreateInstanceArgs(BaseModel):
    ePackageId: str; eClassName: str
    data: dict[str, Any] = Field(description="Attribute values for the new instance")

class ListInstancesArgs(BaseModel):
    ePackageId: str; eClassName: str
    filters: dict[str, Any] | None = Field(default=None, description="Optional query filters")

class GetInstanceArgs(BaseModel):
    ePackageId: str; eClassName: str; instanceId: str

class UpdateInstanceArgs(BaseModel):
    ePackageId: str; eClassName: str; instanceId: str
    data: dict[str, Any]

class DeleteInstanceArgs(BaseModel):
    ePackageId: str; eClassName: str; instanceId: str

def make_instance_tools(client: PrincipiaClient):
    async def _create(ePackageId, eClassName, data):
        return await client.post(_build_path(ePackageId, eClassName, None), data)
    async def _list(ePackageId, eClassName, filters=None):
        return await client.get(_build_path(ePackageId, eClassName, None), params=filters)
    async def _get(ePackageId, eClassName, instanceId):
        return await client.get(_build_path(ePackageId, eClassName, instanceId))
    async def _update(ePackageId, eClassName, instanceId, data):
        return await client.put(_build_path(ePackageId, eClassName, instanceId), data)
    async def _delete(ePackageId, eClassName, instanceId):
        return await client.delete(_build_path(ePackageId, eClassName, instanceId))
    return [
        StructuredTool.from_function(coroutine=_create, name="create_instance",
            description="Create an instance of a generated EClass.", args_schema=CreateInstanceArgs),
        StructuredTool.from_function(coroutine=_list, name="list_instances",
            description="List instances of a generated EClass.", args_schema=ListInstancesArgs),
        StructuredTool.from_function(coroutine=_get, name="get_instance",
            description="Get one instance of a generated EClass by id.", args_schema=GetInstanceArgs),
        StructuredTool.from_function(coroutine=_update, name="update_instance",
            description="Update an instance of a generated EClass.", args_schema=UpdateInstanceArgs),
        StructuredTool.from_function(coroutine=_delete, name="delete_instance",
            description="Delete an instance of a generated EClass.", args_schema=DeleteInstanceArgs),
    ]
```

- [ ] **Step 4: Run to verify it passes** → PASS.

- [ ] **Step 5: Commit**

```bash
git add app/tools/instance_tools.py tests/unit/test_instance_tools.py
git commit -m "feat: configurable instance-CRUD tools (route template door)"
```

> The registry (Task 7) includes these only when `settings.instance_crud_enabled` is true. The mock (Task 10) implements the same default template so integration tests pass without a real backend.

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

## Task 7: Registry + LLM binding

**Files:** `app/tools/registry.py`, `app/agent/llm.py`, `tests/unit/test_registry.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_registry.py
from app.tools.registry import get_tools
from app.tools.http import PrincipiaClient

def test_registry_includes_v1_tools():
    tools = get_tools(PrincipiaClient("http://node", "Bearer t"))
    names = {t.name for t in tools}
    assert "create_project" in names and "create_metamodel" in names
    assert "list_projects" in names
    assert "run_eol_sysml" in names and "run_eol_gsn" in names
    assert "create_instance" not in names  # EMF deferred (instance_crud_enabled=False)
    assert len(tools) >= 6  # 3 table-driven REST + list_projects + 2 EOL
```

- [ ] **Step 2: Run to verify it fails** → FAIL.

- [ ] **Step 3: Write `app/tools/registry.py`**

```python
from app.tools.specs import TOOL_SPECS
from app.tools.factory import make_rest_tool
from app.tools.project_tools import make_list_projects_tool
from app.tools.eol_tools import make_eol_tools
from app.tools.http import PrincipiaClient
from app.config import settings

def get_tools(client: PrincipiaClient):
    tools = [make_rest_tool(spec, client) for spec in TOOL_SPECS]   # create_project, get_project, create_metamodel
    tools.append(make_list_projects_tool(client))                  # 2-call merge tool
    sysml, gsn = make_eol_tools(client)
    tools.extend([sysml, gsn])
    if settings.instance_crud_enabled:                             # EMF deferred → OFF in v1
        from app.tools.instance_tools import make_instance_tools
        tools.extend(make_instance_tools(client))
    return tools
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
git commit -m "feat: tool registry + DeepSeek LLM binding"
```

---

## Task 8: LangGraph graph (tested with a stub LLM)

> Test routing/looping without calling DeepSeek by injecting a fake chat model that emits scripted tool calls.

**Files:** `app/agent/state.py`, `app/agent/graph.py`, `tests/unit/test_graph.py`

- [ ] **Step 1: Write `app/agent/state.py`**

```python
from typing import Annotated, Any
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
```

- [ ] **Step 2: Write the failing test**

```python
# tests/unit/test_graph.py
import pytest
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import MemorySaver
from app.agent.graph import build_graph

class FakeModel:
    def __init__(self, scripted): self._s = scripted; self._i = 0
    def bind_tools(self, tools): return self
    async def ainvoke(self, messages, *a, **k):
        msg = self._s[self._i]; self._i += 1; return msg

@pytest.mark.asyncio
async def test_graph_runs_tool_then_finishes():
    async def _echo(x: str): return {"echoed": x}
    tool = StructuredTool.from_function(coroutine=_echo, name="echo", description="echo")
    scripted = [
        AIMessage(content="", tool_calls=[{"name": "echo", "args": {"x": "hi"}, "id": "1"}]),
        AIMessage(content="done"),
    ]
    graph = build_graph(model=FakeModel(scripted), tools=[tool], checkpointer=MemorySaver())
    out = await graph.ainvoke(
        {"messages": [HumanMessage(content="go")]},
        config={"configurable": {"thread_id": "t1"}, "recursion_limit": 10})
    assert out["messages"][-1].content == "done"
    assert any(isinstance(m, ToolMessage) for m in out["messages"])
```

- [ ] **Step 3: Run to verify it fails** → FAIL (graph missing).

- [ ] **Step 4: Write `app/agent/graph.py`**

```python
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode
from app.agent.state import AgentState

def build_graph(model, tools, checkpointer):
    bound = model.bind_tools(tools)

    async def agent_node(state: AgentState):
        reply = await bound.ainvoke(state["messages"])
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
    return g.compile(checkpointer=checkpointer)
```

- [ ] **Step 5: Run to verify it passes** → PASS.

- [ ] **Step 6: Commit**

```bash
git add app/agent/state.py app/agent/graph.py tests/unit/test_graph.py
git commit -m "feat: LangGraph agent/tool loop with checkpointer"
```

---

## Task 9: `/ai/chat` router + app wiring (MongoDB checkpointer)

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
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from app.models.schemas import ChatRequest, ChatResponse, ToolResult
from app.agent.graph import build_graph
from app.agent.llm import build_llm
from app.agent.prompts.select import build_system_prompt
from app.tools.http import PrincipiaClient
from app.tools.registry import get_tools
from app.config import settings

router = APIRouter()

def get_model_dep():            # overridable in tests
    return build_llm()

def get_checkpointer():         # set by app lifespan; patched in tests
    return router.state_checkpointer

def _context_info(req: ChatRequest) -> str:
    lines = [f"User ID: {req.userId}"]
    for label, val in [("Current Project ID", req.currentProjectId),
                       ("Current EPackage ID", req.currentEPackageId),
                       ("Current SysML v2 Model ID", req.currentSysmlModelId),
                       ("Current GSN Model ID", req.currentGsnModelId)]:
        if val: lines.append(f"{label}: {val}")
    return "## Current Context\n" + "\n".join(lines)

@router.post("/ai/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, authorization: str | None = Header(default=None),
               model=Depends(get_model_dep)):
    client = PrincipiaClient(settings.node_api_url, authorization)
    tools = get_tools(client)
    graph = build_graph(model=model, tools=tools, checkpointer=get_checkpointer())
    system = build_system_prompt(req.mode, _context_info(req))
    messages = [{"role": "system", "content": system},
                *req.conversationHistory,
                HumanMessage(content=req.message)]
    result = await graph.ainvoke(
        {"messages": messages},
        config={"configurable": {"thread_id": req.threadId}, "recursion_limit": settings.recursion_limit})
    msgs = result["messages"]
    final = next((m.content for m in reversed(msgs) if isinstance(m, AIMessage) and m.content), "")
    tool_results = [ToolResult(toolName=getattr(m, "name", "tool"), toolInput={}, toolResult=m.content)
                    for m in msgs if isinstance(m, ToolMessage)]
    return ChatResponse(message=final or "I couldn't complete this request.",
                        threadId=req.threadId, toolResults=tool_results, usage={})
```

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

- [ ] **Step 1: Write `mock-principia/main.py`** — a FastAPI app implementing the **v1** contract paths with deterministic canned responses: `POST /user/project/add/{userId}` → `{"ActionType":"OK","data":{"_id":"p-mock","name":<body.name>}}`; `GET /user/project/get/{id}`; `GET /user/project/getByOwner/{userId}` + `getByCollaborator/{userId}`; `POST /user/project/metamodel/add/{id}`; `POST /ai/eol` → `{"output":"mock-eol-output"}`. Echo request id/name back so assertions are meaningful. (EMF/instance routes are NOT mocked in v1 — deferred.)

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

- [ ] **Step 2: Write `docs/ACCEPTANCE.md`** — the acceptance checklist from spec §9 (all 6 v1 tools callable: `create_project`, `list_projects`, `get_project`, `create_metamodel`, `run_eol_sysml`, `run_eol_gsn`; EMF tools deferred & `list_generated_services` dropped; mode-aware prompts, EOL via `/ai/eol`, JWT never logged, threadId persistence, CI green against mock).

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

- **Spec coverage:** §5 internals → Tasks 1–9; §6 contract/mock → Tasks 4,10; §6.4 `X-Contract-Version` → Task 3 (`PrincipiaClient`); §7 repo layout + handover → Tasks 1,11,12; §9 testing → Tasks throughout + Task 12 acceptance; §5.1 checkpointer → Task 9; §2 decisions (LangGraph/DeepSeek/threadId/non-streaming) → Tasks 7,8,9.
- **Placeholder check:** `TOOL_SPECS` (Task 4 Step 1) is the one place requiring transcription from the contract — concrete examples given; the contract is the authoritative source, not a placeholder.
- **Type consistency:** `build_graph(model, tools, checkpointer)` signature consistent across Tasks 8 & 9; `PrincipiaClient(base_url, jwt)` consistent across Tasks 3,4,5,7,9; `get_model_dep`/`get_checkpointer` overridable points consistent across Tasks 9 & its test.
- **Risk:** `langgraph-checkpoint-mongodb` API (`MongoDBSaver.from_conn_string`) — verify exact import/signature against the installed version during Task 9; adjust the lifespan if the package exposes an async saver.
