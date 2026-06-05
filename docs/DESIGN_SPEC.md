# Isaac Agent Service — Design Spec

**Date:** 2026-06-03
**Status:** Approved (design); pending implementation plan
**Topic:** Re-platform the in-app AI assistant ("Isaac") as a standalone, framework-based agent microservice with clean separation, developed in an independent repo and integrated into Principia at release time.

---

## 1. Background & Motivation

Today the AI assistant ("Isaac") is a **hand-rolled agent loop** living in-process inside the
Node/Express backend:

- `server/core/routers/ai/AIRouter.js` → `AIController.js` → `AIService.js` (~895 lines).
- `AIService.js` implements its own agentic loop (call model → if `tool_calls`, execute,
  append results, repeat; `MAX_TOOL_ITERATIONS = 5`).
- Model provider is **DeepSeek** (`deepseek-chat`) via an OpenAI-compatible client.
- **27 tools** in OpenAI function-calling format (25 REST/service tools + 2 EOL query tools) in legacy Isaac, executed in a `switch` in `executeTool()`. **v1 narrows the active scope to 5 tools**: `create_project`, `list_projects`, `get_project`, `run_eol_sysml`, `run_eol_gsn`. Everything else (EMF/Ecore metamodel CRUD, EMF instance CRUD, code generation, `create_metamodel`, `list_generated_services`) is **excluded from v1** — the backend surface is unstable and the legacy LLM-facing capability hints around those tools are not worth carrying.
- Tools in legacy Isaac call the **service layer directly** in-process (`ProjectService`, etc.), except the two EOL tools which HTTP-call the Java Epsilon service.
- Mode-aware system prompts in `server/core/services/ai/prompts/`
  (`default`, `domainModel`, `requirement`, `stateMachine`, `gsn`) plus `eolReference.js`.
- Conversation is **stateless**: the frontend stores history in `localStorage` and replays it
  on each call.

This design re-platforms Isaac as a **separate out-of-process agent service (Option B —
clean separation)**, built on **LangGraph**, developed by colleagues in an **independent git
repo** (`github.com/wrwei/issac`, locally `C:\Users\Will\Git\issac`), and integrated into
Principia by **copying at release time**.

### Why this is now low-cost

The repo already contains a **Python microservice precedent**:
`principia_prototype/python-services/calculation-service` is a FastAPI service (Python 3.11,
`fastapi`/`uvicorn`/`pydantic`) with `app/{routers,services,models}`, a `Dockerfile`,
`/health` + `/docs`, and launcher scripts, already wired to Node via `PYTHON_SERVICE_URL`
(port 8082). The "ship a second runtime" cost of Option B is therefore already paid in
principle — there is a proven layout to follow. (It is currently the *only* service under
`python-services/`.)

---

## 2. Decisions (locked during brainstorming)

| # | Decision | Choice |
|---|----------|--------|
| 1 | v1 capability scope | **Projects (3) + EOL (2).** v1 = **5 tools**: `create_project`, `list_projects`, `get_project`, `run_eol_sysml`, `run_eol_gsn`. EMF/Ecore (metamodel, instances, codegen), `create_metamodel`, and `list_generated_services` are **excluded** — backend unstable / not worth the LLM-surface footprint |
| 2 | Agent framework | **LangGraph** (graph-based, checkpointed, native streaming-ready) |
| 3 | Auth model | **JWT passthrough** — agent forwards the user's token; no new identity |
| 4 | Frontend route | **Proxy through Node** — frontend still calls `/ai/chat`; Node forwards |
| 5 | Conversation memory | **LangGraph checkpointer + thread IDs** (MongoDB-backed, server-side) |
| 6 | LLM provider | **Keep DeepSeek** (`deepseek-chat`, OpenAI-compatible via `ChatOpenAI`) |
| 7 | Streaming | **Non-streaming for v1**; full reply + tool results in one response |
| 8 | Tool→backend strategy | **Approach C (hybrid)** — agent calls Node REST only; reuse existing routes; add one `/ai/eol` proxy |
| 9 | Service placement | **Independent repo** `issac`; *not* nested under `python-services/` |
| 10 | Integration mechanism | **Copy at release time** — repos stay fully independent; Principia vendors a pinned `issac` version when packaging |

---

## 3. Architecture & Topology

A new Python/FastAPI service (the `issac` repo) owns the agent. The frontend is unchanged in
shape (still `POST /ai/chat`); the Node backend becomes a **proxy + gateway**. The user's JWT
travels the entire path.

```
                    user's JWT travels the whole way ►
┌──────────┐  /ai/chat        ┌──────────────┐  /ai/chat (proxy)   ┌──────────────────────┐
│ Frontend │ ───────────────► │ Node backend │ ──────────────────► │  Agent service       │
│ AI panel │                  │  (Express)   │ ◄────────────────── │  (FastAPI + LangGraph)│
└──────────┘ ◄─────────────── └──────┬───────┘   {message, …}      └──────────┬───────────┘
                                      │  ▲                                     │ tools call back
                                      │  │  existing REST routes + new /ai/eol │ (same JWT)
                                      │  └─────────────────────────────────────┘
                                      ▼
                         ┌─────────────────────────┐        ┌────────────────────┐
                         │ Node services / Mongo    │        │ Java Epsilon (8081) │
                         │ (ecore, project, codegen)│        │ (EOL execution)     │
                         └─────────────────────────┘        └────────────────────┘
                                                                       ▲
                                      new POST /ai/eol on Node proxies to Java
```

**Key points**
- **New service location:** developed in the standalone `issac` repo; runs on port **8083**.
- **Node is the single gateway.** The agent never touches Mongo or Java directly. Its *entire*
  dependency surface is the Node REST API, called with the forwarded user JWT.
- **One new Node route:** `POST /ai/eol` proxies EOL to Java via `getJavaServiceHeaders()`.
- **`/ai/chat` becomes a proxy** to `AGENT_SERVICE_URL`. The in-process `AIService` agent loop
  is retired, kept one release behind an `AGENT_MODE=legacy|service` flag for rollback.

---

## 4. Node-Side Changes & Auth/JWT Flow

The Node backend's responsibilities shrink to **proxy + gateway**.

### 4.1 `POST /ai/chat` (modified)
- Stops calling the in-process `AIService`.
- Forwards the request body **plus the caller's `Authorization` header** to
  `${AGENT_SERVICE_URL}/ai/chat`, and relays the response.
- Behind `AGENT_MODE`: `service` (new path) vs `legacy` (old in-process path) for one release,
  then `legacy` is removed.

### 4.2 `POST /ai/eol` (new — the only new capability)
- Body: `{ language: 'eol', program: string, sysmlModelId?: string, gsnModelId?: string }`.
- Auth-guarded like any user route.
- Proxies to Java Epsilon: `/epsilon/mongodb` (sysml) or `/epsilon/gsn` (gsn) using the existing
  `getJavaServiceHeaders()`.
- Purpose: the agent never holds the Java service token; Node stays the single gateway to Java.

### 4.3 JWT flow (end to end)
```
panel ──Authorization: Bearer <userJWT>──► Node /ai/chat
Node  ──forwards same Bearer──►            agent /ai/chat     (agent mints no tokens)
agent tool ──forwards same Bearer──►       Node /eclass, /ai/eol, …
Node auth middleware validates the JWT exactly as for any user request
```
The agent treats the JWT as an **opaque pass-through credential** carried in per-request
LangGraph state — never logged, never exposed to the LLM, never placed in a tool argument.
Net effect: the agent can do **exactly** what the user can do, nothing more.

---

## 5. Agent Service Internals

```
app/
├── main.py                  # FastAPI: /health, /ai/chat, lifespan (Mongo checkpointer init)
├── config.py                # env: DEEPSEEK_API_KEY, NODE_API_URL, MONGODB_URI, MODEL_NAME, PORT
├── routers/
│   └── chat.py              # POST /ai/chat → build state, invoke graph, return result
├── agent/
│   ├── graph.py             # LangGraph: agent node ⇄ tool node, compiled w/ checkpointer
│   ├── llm.py               # ChatOpenAI(base_url=deepseek).bind_tools(...)
│   ├── state.py             # AgentState (messages, context, jwt)
│   └── prompts/             # default / domain_model / requirement / state_machine / gsn (ported)
├── tools/
│   ├── registry.py          # assembles tool list (+ mode-specific context)
│   ├── project_tools.py     # create/list/get project   [v1]
│   ├── eol_tools.py         # run_eol_sysml, run_eol_gsn → Node POST /ai/eol [v1]
│   └── http.py              # PrincipiaClient: httpx wrapper; injects forwarded JWT
└── models/schemas.py        # pydantic: ChatRequest, ChatResponse, ToolResult
```

### 5.1 LangGraph graph (`graph.py`)
Standard two-node agent loop:
- `agent` node → calls DeepSeek with bound tools + system prompt; if reply has tool calls →
  route to `tools`, else `END`.
- `tools` node → `ToolNode` executes the called tools, appends results, loops back to `agent`.
- Compiled with a **MongoDB checkpointer** (`langchain-mongodb` / `langgraph-checkpoint-mongodb`)
  keyed by conversation `thread_id`. Replaces the manual 5-iteration while-loop. **Recursion limit
  ≈ 10** bounds runaway loops.

### 5.2 Tool layer (heart of Approach C)
Every tool is a `@tool`-decorated function that reaches Principia **only** via `PrincipiaClient`
(httpx). Examples: `create_project` → `POST {NODE_API_URL}/user/project/add/{userId}`; `run_eol_sysml` →
`POST {NODE_API_URL}/ai/eol`. No tool touches Mongo or Java directly. The JWT is read from
per-request state/`config` and injected into headers — never an LLM-visible tool argument.

### 5.3 Prompts & context
Ported from `server/core/services/ai/prompts/` (5 modes) plus `eolReference.js`, with the
EMF/Ecore-only paragraphs removed to match v1's leaner tool scope (the legacy "Direct tools —
create/list/manage EPackages, EClasses, attributes, references, code generation" lines are
stripped). The pre-extracted bodies live in [`issac/docs/prompts/`](prompts/). Same mode-aware
selection and context injection (`currentProjectId`/`currentSysmlModelId`/`currentGsnModelId`/`mode`),
including the "always pass sysmlModelId/gsnModelId to the EOL tool" guidance.

---

## 6. The Contract & Mock (Handover Boundary)

Independent development depends on a **frozen contract**, defined as OpenAPI + a prose doc,
mirrored in both repos.

### 6.1 Inbound contract (`/ai/chat`)
- **Request:** `{ message, conversationHistory?, threadId, userId, mode, currentProjectId?,
  currentDsmId?, currentSysmlModelId?, currentGsnModelId? }`
  (adds `threadId` vs today, for the checkpointer).
- **Response:** `{ message, threadId, toolResults[], usage }`.

### 6.2 Outbound contract (Principia REST)
The curated set of endpoints the **5 v1 tools** call: project routes (`/user/project/...`) and
`POST /ai/eol`. Each documented with method, path, request schema, response schema, and the
JWT header requirement. EMF/Ecore routes (metamodel CRUD, EMF instances, codegen) and the
`create_metamodel` route are **excluded from v1** and are not part of the contract.

### 6.3 Mock Principia backend
A small FastAPI app shipped **inside `issac`** (`mock-principia/`) implementing the outbound
contract with deterministic canned responses + fixtures. Colleagues run `issac` against the mock
locally and in CI; they never need MongoDB, Java, or the real Node backend.

### 6.4 Drift protection
Principia owns a **contract-conformance test** asserting the real Node routes match
`outbound-principia.openapi.yaml`, so the mock cannot silently drift from reality. The agent
sends an `X-Contract-Version` header; Node logs a warning on mismatch.

---

## 7. The `issac` Repo Layout & Handover Package

The `issac` repo *is* the agent service, fully standalone (clone → `pip install` → run against
the mock → test, with zero Principia dependencies).

```
issac/                              (github.com/wrwei/issac)
├── app/                            # the agent service (Section 5)
├── mock-principia/                 # standalone FastAPI stub of the outbound contract
│   ├── main.py                     # canned project + eol responses
│   └── fixtures/
├── contract/                       # FROZEN boundary (source of truth, mirrored in Principia)
│   ├── inbound-ai-chat.openapi.yaml
│   ├── outbound-principia.openapi.yaml
│   └── CONTRACT.md                 # auth/JWT rules, error shapes, examples, version
├── tests/
│   ├── unit/                       # per-tool, prompt selection, graph routing
│   ├── integration/                # full /ai/chat runs against mock-principia
│   └── fixtures/
├── docs/
│   ├── HANDOVER.md                 # build/run/test; architecture; 5-tool catalogue
│   ├── ACCEPTANCE.md               # definition of done + acceptance criteria per tool
│   └── porting-notes.md           # each v1 tool → endpoint + behaviour mapping
├── requirements.txt  Dockerfile  start.sh  start.bat
├── .github/workflows/ci.yml        # lint + unit + integration (against mock) on every PR
└── README.md
```

### 7.1 Handover package (for independent work)
- `docs/HANDOVER.md` — architecture, local setup (`start mock` → `start agent` → curl
  `/ai/chat`), and the v1 **5-tool catalogue** (name, description, args schema, target endpoint).
- `contract/` — frozen OpenAPI + `CONTRACT.md`; the colleagues' single source of truth.
- Ported `prompts/` (5 modes) + `eolReference.js` content (EMF-only paragraphs stripped).
- `docs/ACCEPTANCE.md` — acceptance criteria (see §9).

### 7.2 Division of labour
- **Colleagues (in `issac`):** agent, tools, mock, tests, CI, docs.
- **Principia side (us):** contract definition, new `POST /ai/eol`, `/ai/chat` proxy change,
  contract-conformance test, release-time copy + manifest.

---

## 8. Integration, Packaging & Versioning

### 8.1 Copy at release time
- Principia release script `scripts/distribution/vendor-agent.sh` clones `issac` at a **pinned
  tag**, copies `app/ requirements.txt Dockerfile start.*` into `dist/.../agent-service/`
  (the mock, contract, and tests are **not** shipped).
- Records the exact commit/tag in `dist/agent-service/RELEASE_MANIFEST.json` for traceability
  (mitigates the lack of git submodule/subtree version linkage).
- The dist launcher starts the agent service alongside Node/Java/Mongo. A Python runtime on the
  target is a documented deployment prerequisite (as it already is for the calc service).
- `AGENT_SERVICE_URL` (Node→agent) and `NODE_API_URL` (agent→Node) wired via env in dist config.

### 8.2 Versioning & drift
- Contract is versioned; `X-Contract-Version` header on agent→Node calls; Node warns on mismatch.
- Principia CI runs the contract-conformance test; a Principia change that breaks the contract
  fails CI before release.

---

## 9. Testing Strategy & Acceptance

| Layer | Where | What |
|---|---|---|
| Unit | issac | each tool builds the right request; prompt selection by mode; graph routing / recursion bound |
| Integration | issac | full `/ai/chat` agentic runs against `mock-principia`; checkpointer persistence by `threadId` |
| Contract | Principia | real Node routes conform to the OpenAPI the mock implements |
| E2E (smoke) | Principia | one scripted chat through real Node → real agent → real Java/Mongo before release |

**Acceptance criteria:**
- All 5 v1 tools (`create_project`, `list_projects`, `get_project`, `run_eol_sysml`, `run_eol_gsn`) callable and behaviourally equivalent to the legacy in-process Isaac for the same subset.
- Mode-aware prompts select correctly for `default`/`domain-model`/`requirement`/
  `state-machine`/`gsn`.
- EOL runs via `POST /ai/eol` (agent holds no Java token).
- JWT pass-through works; token never logged or exposed to the LLM.
- Conversation persists by `threadId` via the MongoDB checkpointer.
- All green in `issac` CI against the mock; Principia contract-conformance + smoke E2E pass.

---

## 10. Error Handling

- **Tool HTTP failure** → structured `{ error, success: false }` returned to the model (as today)
  so it can recover within the recursion limit.
- **Agent-service outage** → Node proxy returns a clean `502` with a user-friendly panel message.
- **Recursion-limit hit** → the "couldn't complete after several attempts" fallback message.
- **Auth failure** (expired/invalid JWT) → propagated from Node's auth middleware as `401`;
  panel prompts re-login.

---

## 11. Out of Scope (v1 / YAGNI)

- Streaming (SSE) responses — deferred to a fast-follow.
- Provider-agnostic model config — stays on DeepSeek; swap is a later config change.
- Autonomous/background agent runs (no user JWT to borrow) — not needed for chat.
- Git submodule/subtree integration — explicitly rejected in favour of copy-at-release.
- **EMF / Ecore tools (Ecore metamodel CRUD, EMF instance CRUD, code generation), `create_metamodel`, and `list_generated_services`** — excluded from v1. The Ecore backend surface is unstable and the LLM-facing capability hints around those tools are not worth carrying. If/when the EMF backend stabilizes, re-audit and add tools then.

---

## 12. Open Questions / Risks

- **Python in the dist:** desktop SEA distribution must ensure a Python runtime is available for
  the agent service (same prerequisite as the calc service). Confirm the dist launcher + packaging
  handle two Python services.
- **Checkpointer store:** confirm the agent reuses the existing MongoDB instance (`MONGODB_URI`)
  vs a dedicated DB/collection for LangGraph checkpoints.
- **Contract completeness:** verify every one of the 5 v1 tools maps cleanly to an existing Node
  route; any gap becomes a small new Node endpoint (kept on the Principia side).
- **History vs threadId:** during migration, reconcile the frontend's existing `localStorage`
  history with the new server-side `threadId` model (e.g. seed a thread from replayed history).
```