# Principia Backend API Reference (for the Isaac Agent Service)

**Audience:** engineers building the `issac` agent service.
**Purpose:** the authoritative, code-audited reference for every backend capability a **v1** agent tool calls. This is the **outbound contract** — the agent reaches Principia *only* through these HTTP endpoints, always forwarding the user's JWT.

> Audited directly from the Node/Express source (`principia_prototype/server/core/`) and the Java Micronaut source (`principia_prototype/java-services/`). Where the live backend and the legacy in-process assistant disagree, the **REST endpoint** is authoritative — the agent calls REST, not the in-process service layer.

> ## ⛔ EMF / Ecore APIs are DEFERRED (not in v1)
> The **Ecore metamodel CRUD, EMF instance CRUD, and code generation** APIs are **excluded from v1** — that backend is **subject to change**. Their 20 tools are deferred. The audited detail is preserved in [`api/_deferred/EMF_API.md`](api/_deferred/EMF_API.md) for later re-activation. Do **not** implement those tools or mock them in v1.
>
> **v1 active scope = 6 tools:** `create_project`, `list_projects`, `get_project`, `create_metamodel`, `run_eol_sysml`, `run_eol_gsn` (4 non-EOL + 2 EOL).

---

## Domain API references

For building **future** agent tools against the wider platform, see the per-domain references in [`api/`](api/) — full, code-audited route inventories (all **out of v1 scope**):

| Domain | Doc | v1 agent access today |
|---|---|---|
| SysML v2 (95+ element types, config-driven) | [`api/SYSML_API.md`](api/SYSML_API.md) | via EOL (`run_eol_sysml`) only |
| GSN (Goal Structuring Notation) | [`api/GSN_API.md`](api/GSN_API.md) | via EOL (`run_eol_gsn`) only |
| CAE (Claims-Arguments-Evidence) | [`api/CAE_API.md`](api/CAE_API.md) | none yet (full REST exists) |
| Digital Twin (3D + telemetry) + Modelica/FMU simulation | [`api/DIGITAL_TWIN_API.md`](api/DIGITAL_TWIN_API.md) | none yet (full REST exists) |
| Traceability (cross-model links + digital thread) | [`api/TRACEABILITY_API.md`](api/TRACEABILITY_API.md) | none yet (full REST exists) |
| **EMF / Ecore (metamodel, instances, codegen)** | [`api/_deferred/EMF_API.md`](api/_deferred/EMF_API.md) | **deferred — subject to change** |

Add domain tools later by following the same table-driven pattern (`specs.py` + `make_rest_tool`).

---

## 0. TL;DR — read this first

- **Two backends:** the **Node REST API** (port 3000) and the **Java Epsilon service** (port 8081) for EOL — but the agent only ever calls **Node**. EOL goes through a **new Node route `POST /ai/eol`** that proxies to Java (so the agent never holds the Java token).
- **Auth:** every endpoint is behind global JWT middleware. The agent forwards the user's `Authorization: Bearer <token>` verbatim on every call. Never log it; never put it in an LLM-visible tool argument.
- **Success envelope:** Node returns `{ "ActionType": "OK", "data": <result> }` with HTTP **200**.
- **⚠️ Error quirk:** some endpoints return **HTTP 200** with `{ "ActionType": "ERROR", "message": "..." }`, and a few handlers with no try/catch fall through to an **HTML 500**. Inspect `ActionType`, not just the status code. (Auth failures are a real `401`.)
- **Routers mount at `/`,** so the path written in each router file *is* the full path.

---

## 1. Conventions

### 1.1 Authentication
Global JWT middleware (`server/app.js`) runs before all routers. Send `Authorization: Bearer <userJWT>` on every request. `DEBUG_MODE=true` bypasses auth (dev only); `PRODUCTION_MODE` (SEA build) forces auth on. On success the middleware returns a refreshed token in the `Authorization` **response** header (the agent can ignore it).

### 1.2 Response envelopes
- **Success:** `{ "ActionType": "OK", "data": <payload> }`, HTTP 200.
- **Error:** `{ "ActionType": "ERROR", "message": "<msg>" }` (HTTP 200 or 400/500 depending on handler).
- **No-try/catch handlers** (e.g. `getByName`, `getProjectsByOwner/ByCollaborator`, metamodel `add`/`create`) fall through to Express's default handler → **HTML error page, status 500** (not JSON). Defensive parsing required.

The agent's `PrincipiaClient` should treat both `ActionType: "ERROR"` and non-2xx as a tool failure and return a structured `{ error, success: false }` to the model.

### 1.3 `data` shape caveats
For update / add-link operations, `data` is often the raw Mongoose `updateOne` result (`{ acknowledged, modifiedCount, ... }`), **not** the updated document. Create/get/list endpoints return documents or arrays.

---

## 2. Projects

### 2.1 `create_project` → `POST /user/project/add/:id`
- **Path param:** `:id` = **owner USER id** (⚠️ not a project id; the owner comes from the path, there is no body field for it).
- **Body:** `name` (string, required — unique per owner; duplicate `(name, owner)` → `400`), `description` (string), `collaborators` (ObjectId[]), and optional `manager`, `status`, `priority`, `tags`, `avatar`, `organisation`, `team`, `visibility`, `startDate`, `endDate`, `deadline`.
- **Response:** `200` `{ ActionType:"OK", data:<Project doc, unpopulated> }`. `400` on duplicate name.
- **Side effect:** seeds 9 fixed V-Model `phases`.

### 2.2 `list_projects` → **two calls, merge + de-dupe**
The "all my projects" list requires BOTH:
- `GET /user/project/getByOwner/:id` — `:id` = user id → projects where `owner === id`.
- `GET /user/project/getByCollaborator/:id` — `:id` = user id → projects where `collaborators` contains `id`.
- **Response:** each `200` `{ ActionType:"OK", data:<Project[]> }`. ⚠️ The two endpoints populate **different** fields (only the collaborator response populates `owner`/`manager`). Merge and de-dupe by `_id`. Neither wraps errors in the envelope (no try/catch).

### 2.3 `get_project` → by id or by name
- `GET /user/project/get/:id` — `:id` = **project** id. Populated. `data:null` if no match. `400` if `:id` missing or the literal string `"undefined"`; `500` on cast error. **Preferred.**
- `GET /user/project/getByName/:name` — `:name` = project name. **Not populated**, not owner-scoped (names unique only per owner → may return an arbitrary match). No try/catch.

---

## 3. Metamodels

### 3.1 `create_metamodel` → `POST /user/project/metamodel/add/:id` (recommended)
Creates a metamodel **and** attaches it to a project in one call (no separate attach step needed). This is a Users/Metamodel API, not an Ecore API, so it stays in v1 scope.
- **Path param:** `:id` = **project** id (service throws `Project with id <id> not found` if missing).
- **Body:** `name` (string, required), `description` (string), `type` (number, **required enum** `0`=Ecore, `1`=SysML v2, `2`=UML 2.0). ⚠️ **`ePackage` in the body is ignored**.
- ⚠️ **EMF note:** when `type === 0` the backend auto-creates an Ecore `EPackageInstance` (an EMF concept). While EMF is deferred/unstable, prefer creating SysML/UML metamodels and operating on models via EOL; treat the `type === 0` path as experimental.
- **Response:** `200` `{ ActionType:"OK", data:<Metamodel doc> }`. ⚠️ No try/catch — a missing project or enum-validation error returns an HTML 500, not JSON.

**Alternatives:** `POST /modelling/metamodel/create` (create only, no project link; same body) + `PUT /user/project/addMetamodel/:id` (body `{ metamodelID }`) to attach.

---

## 4. EOL Execution (`run_eol_sysml`, `run_eol_gsn`)

The agent calls a single **new Node route**; Node proxies to the Java Epsilon service. The agent never calls Java directly and never holds the Java token. This is the primary way the v1 agent reads/operates on SysML and GSN models.

### 4.1 Agent-facing: `POST /ai/eol`
- **Request:** `{ "language": "eol", "program": "<eolScript>", "sysmlModelId"?: "<id>", "gsnModelId"?: "<id>" }`.
- **Routing:** `gsnModelId` present → GSN backend (`/epsilon/gsn`); otherwise SysML backend (`/epsilon/mongodb`), passing `sysmlModelId` through (may be absent → queries all elements).
- **Response:** `{ "output": "<stdout>", "generatedText"?: "<egl only>", "error"?: "<msg>" }`. On success `output` defaults to `"(no output)"` when empty. On error, `{ error, output }` (the Java side sets both to the message).

### 4.2 Underlying Java endpoints (reference; agent does NOT call these directly)
- `POST /epsilon/mongodb` (SysML) — `RunEpsilonMongoDBRequest`: `language` (req), `program` (req), optional `secondProgram`, `connectionString`, `databaseName`, `collectionName` (default `selements`), `modelName` (default `"SysML"` → the `SysML!` prefix), `ownerPackageId`, `sysmlModelId`. The agent sends only `{ language, program, sysmlModelId? }`.
- `POST /epsilon/gsn` (GSN/SACM) — `RunEpsilonGSNRequest`: same shape, `collectionName` default `sacmelements`, `modelName` default `"GSN"` → the `GSN!` prefix, `gsnModelId`.
- **Response DTO `EpsilonExecutionResponse`:** `output` (always set for `eol`; stdout from `println`), `error`, `generatedText` (EGL only), `generatedFiles` (EGX/pinset only). Changes are **persisted to MongoDB** (Mongo-backed model).

### 4.3 EOL scripting conventions (for tool descriptions / prompts)
- **SysML:** use the `SysML!` model prefix, e.g. `SysML!SPartDefinition.all`. `println()` to emit output. `sysmlModelId` scopes to one model; omit → all SysML elements.
- **GSN:** use the `GSN!` prefix, e.g. `GSN!Goal.all` (GSN + SACM elements). `gsnModelId` scopes; omit → all.
- The agent should always pass the current model id when one is in context (the system prompt enforces this). Only `println()` output reaches `output`; plain `eol` never populates `generatedText`.

---

## 5. Quick map: v1 tool → endpoint

| Tool | Endpoint(s) | Status |
|---|---|---|
| create_project | `POST /user/project/add/:userId` | ✅ |
| list_projects | `GET /user/project/getByOwner/:userId` + `GET /user/project/getByCollaborator/:userId` | ✅ (2 calls) |
| get_project | `GET /user/project/get/:id` \| `getByName/:name` | ✅ |
| create_metamodel | `POST /user/project/metamodel/add/:projectId` | ✅ (`type=0` touches EMF — experimental) |
| run_eol_sysml / run_eol_gsn | `POST /ai/eol` → Java `/epsilon/mongodb` \| `/epsilon/gsn` | ✅ (new Node route) |
| *(20 EMF tools)* | *see [`api/_deferred/EMF_API.md`](api/_deferred/EMF_API.md)* | ⛔ **deferred** |

---

*Generated from a read-only audit of the Principia backend. If a discrepancy is found during implementation, the running backend is the source of truth — update this doc and the `outbound-principia.openapi.yaml` contract together.*

---

## 6. Legacy tool descriptions (verbatim, for parity)

These are the **exact strings** the legacy in-process Isaac agent passed to the LLM for the 6 v1 tools, lifted verbatim from `principia_prototype/server/core/services/ai/AIService.js`. **Use these strings as the `name`, `description`, and `args_schema` field descriptions** in `app/tools/specs.py` / `app/tools/eol_tools.py` / `app/tools/project_tools.py` (Tasks 4 & 5 of [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md)). The plan's example strings are placeholders; these are the canonical ones. Acceptance §9 *"behaviourally equivalent to current Isaac"* requires them.

### 6.1 `create_project`
- **Description:** *Creates a new project with the given name and optional description. Returns the created project with its ID.*
- **Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `name` | string | yes | The name of the project to create |
| `description` | string | no | Optional description of the project |

> `userId` is injected from per-request state (path param), not asked from the LLM. See §7.

### 6.2 `list_projects`
- **Description:** *Lists all projects owned by or shared with the current user. Returns an array of projects.*
- **Parameters:** none.

> Implementation is a 2-call merge (`/getByOwner/:userId` + `/getByCollaborator/:userId`) — see §2.2. `userId` comes from per-request state.

### 6.3 `get_project`
- **Description:** *Gets detailed information about a specific project by its ID or name.*
- **Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `projectId` | string | no¹ | The MongoDB ID of the project |
| `projectName` | string | no¹ | The name of the project (alternative to projectId) |

¹ At least one of `projectId` / `projectName` must be present. Prefer `projectId` (populated, deterministic — see §2.3).

### 6.4 `create_metamodel`
- **Description:** *Creates a new Metamodel entity and optionally links it to a project. A metamodel wraps an EPackage.*
- **Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `name` | string | yes | The name of the metamodel |
| `description` | string | no | Description of the metamodel |
| `type` | integer | no | Metamodel type: 0=Ecore, 1=SysMLv2, 2=UML2.0 (default: 0) |
| `ePackageId` | string | no | The MongoDB ID of the EPackage to link |
| `projectId` | string | no | Optional project ID to add this metamodel to |

> ⚠️ The backend route used in v1 is the **project-attached** variant `POST /user/project/metamodel/add/:id` (see §3.1), which takes `projectId` in the **path**. The LLM-facing `projectId` argument is therefore lifted from the body into the URL by the tool implementation. **`ePackageId` in the body is ignored** by that route — keep the argument so the LLM-visible tool surface matches Isaac, but do not send it in the request body for v1.

### 6.5 `run_eol_sysml`
- **Description:** *Executes an EOL (Epsilon Object Language) script against the current SysML v2 model in MongoDB. Use this to query, create, modify, or delete SysML model elements. The script output (from println statements) is returned. Changes are persisted to MongoDB after execution.*
- **Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `eolScript` | string | yes | The EOL script to execute. Use 'SysML!' as the model prefix (e.g., SysML!SPartDefinition.all). Use println() to output results. |
| `sysmlModelId` | string | no | The MongoDB ID of the SysMLModel to scope the query to. If not provided, queries all SysML elements. |

### 6.6 `run_eol_gsn`
- **Description:** *Executes an EOL (Epsilon Object Language) script against the current GSN (Goal Structuring Notation) model in MongoDB. Use this to query, create, modify, or delete GSN/SACM elements. The script output (from println statements) is returned. Changes are persisted to MongoDB after execution.*
- **Parameters:**

| Name | Type | Required | Description |
|---|---|---|---|
| `eolScript` | string | yes | The EOL script to execute. Use 'GSN!' as the model prefix (e.g., GSN!Goal.all). Use println() to output results. |
| `gsnModelId` | string | no | The MongoDB ID of the GSNModel to scope the query to. If not provided, queries all GSN elements. |

---

## 7. Context block format (injected per request)

Every `/ai/chat` request includes optional context fields (`userId`, `currentProjectId`, `currentEPackageId`, `currentDsmId`, `currentSysmlModelId`, `currentGsnModelId`). The agent renders these into a **"Current Context"** block that is appended to the mode prompt as part of the system message. The legacy renderer (in `AIService.js` lines ~700–740) builds the block exactly as below — **match this format verbatim** so the LLM behaviour matches Isaac.

```
## Current Context
User ID: <userId>
Current Project ID: <currentProjectId>                       ← omit line when null
Current EPackage ID: <currentEPackageId>                     ← omit line when null
Note: When the user says "add a class" or "create an attribute" without specifying a package, use the current EPackage ID (<currentEPackageId>).
Current DSM/Model ID: <currentDsmId>                         ← omit line when null
Current SysML v2 Model ID: <currentSysmlModelId>             ← omit line when null
**IMPORTANT:** When using the `run_eol_sysml` tool, always pass sysmlModelId="<currentSysmlModelId>" to scope queries to the user's current model.
Current GSN Model ID: <currentGsnModelId>                    ← omit line when null
**IMPORTANT:** When using the `run_eol_gsn` tool, always pass gsnModelId="<currentGsnModelId>" to scope queries to the user's current model.
```

Rules:
1. **User ID is always present** (it's required on `/ai/chat`).
2. Other lines are emitted only when their context field is present.
3. The two `**IMPORTANT:**` reminders are emitted **only** when the corresponding model id is present — they're what gets the LLM to actually pass `sysmlModelId` / `gsnModelId` on EOL calls.
4. The `Note:` for `currentEPackageId` is emitted **only** when that id is present.
5. There is also a legacy **"Generated Code Information"** block appended after the EPackage line when generated code exists for that EPackage (reads a README from disk). It is **deferred along with the EMF surface** — do not implement in v1.

This block goes into `_context_info()` in `app/routers/chat.py` (Task 9 Step 3 of the plan). Replace the plan's placeholder body with this format.

---

## 8. Concrete request / response examples

The shapes in §2–4 are written declaratively. The examples below are full JSON bodies a tool author can paste into curl to exercise the contract — and the mock author can return verbatim to keep test traffic realistic.

### 8.1 `/ai/chat` — agent inbound contract

**Request** (frontend → Node → agent; same body shape on both hops):

```json
{
  "message": "List my projects",
  "userId": "65f1c4a7c0e4d8f3b2a91234",
  "threadId": "thread-65f1c4a7c0e4d8f3b2a91234-1717689600000",
  "mode": "default",
  "conversationHistory": [
    { "role": "user", "content": "Hi" },
    { "role": "assistant", "content": "Hello! How can I help with your Principia models today?" }
  ],
  "currentProjectId": null,
  "currentEPackageId": null,
  "currentDsmId": null,
  "currentSysmlModelId": null,
  "currentGsnModelId": null
}
```

**Notes**
- `conversationHistory` items use the OpenAI-style `{role, content}` shape (`role` ∈ `user|assistant`). LangChain message coercion is the agent's responsibility, not the caller's.
- `mode` ∈ `default | domain-model | requirement | state-machine | gsn` (kebab-case, exactly as the prompt selector keys in `prompts/select.py`).
- `threadId` is the LangGraph checkpointer key. Convention: `thread-<userId>-<initial timestamp ms>`. The agent must accept any string the caller chose — do not validate format.
- All five `current*Id` fields are optional and may be `null` or omitted entirely.

**Successful response:**

```json
{
  "message": "You have 3 projects: \"AV system\", \"Hydrogen plant\", \"Demo sandbox\". Open any of them and I can show you what's inside.",
  "threadId": "thread-65f1c4a7c0e4d8f3b2a91234-1717689600000",
  "toolResults": [
    {
      "toolName": "list_projects",
      "toolInput": {},
      "toolResult": [
        { "_id": "65a1...c8", "name": "AV system", "owner": "65f1c4a7c0e4d8f3b2a91234" },
        { "_id": "65a2...d9", "name": "Hydrogen plant", "owner": "65f1c4a7c0e4d8f3b2a91234" },
        { "_id": "65a3...ea", "name": "Demo sandbox", "owner": "65f1c4a7c0e4d8f3b2a91234" }
      ]
    }
  ],
  "usage": { "prompt_tokens": 412, "completion_tokens": 96, "total_tokens": 508 }
}
```

**Error response (recursion-limit hit):**

```json
{
  "message": "I couldn't complete this request after several attempts. Please try rephrasing or breaking it into smaller steps.",
  "threadId": "thread-65f1c4a7c0e4d8f3b2a91234-1717689600000",
  "toolResults": [],
  "usage": {}
}
```

### 8.2 `create_project` — happy path

**Request** (`POST /user/project/add/65f1c4a7c0e4d8f3b2a91234`):

```json
{ "name": "Demo sandbox", "description": "Scratch space" }
```

**Response (200):**

```json
{
  "ActionType": "OK",
  "data": {
    "_id": "65a3b1c2d4e5f60718293a4b",
    "name": "Demo sandbox",
    "description": "Scratch space",
    "owner": "65f1c4a7c0e4d8f3b2a91234",
    "collaborators": [],
    "phases": [
      { "phase_name": "Requirements", "models": [] },
      { "phase_name": "Architecture",  "models": [] }
      // ... 7 more — 9 fixed V-Model phases seeded by the controller
    ],
    "createdAt": "2026-06-05T11:00:00.000Z",
    "updatedAt": "2026-06-05T11:00:00.000Z",
    "__v": 0
  }
}
```

### 8.3 `create_project` — duplicate name (400)

**Response:**

```json
{ "ActionType": "ERROR", "message": "Project name already exists for this owner" }
```

### 8.4 `list_projects` — happy path

**Two requests** (parallel is fine):
```
GET /user/project/getByOwner/65f1c4a7c0e4d8f3b2a91234
GET /user/project/getByCollaborator/65f1c4a7c0e4d8f3b2a91234
```

**Response — `getByOwner` (200):**

```json
{
  "ActionType": "OK",
  "data": [
    { "_id": "65a1...c8", "name": "AV system",      "owner": "65f1c4a7c0e4d8f3b2a91234", "collaborators": [] }
  ]
}
```

**Response — `getByCollaborator` (200, note `owner` is *populated* here):**

```json
{
  "ActionType": "OK",
  "data": [
    {
      "_id": "65a3...ea",
      "name": "Demo sandbox",
      "owner": { "_id": "65f0...11", "name": "Alice" },
      "collaborators": ["65f1c4a7c0e4d8f3b2a91234"]
    }
  ]
}
```

Merge by `_id`; the populated `owner` from the collaborator response is preferred.

### 8.5 `get_project` — happy path

**Request:** `GET /user/project/get/65a3b1c2d4e5f60718293a4b`

**Response (200):**

```json
{
  "ActionType": "OK",
  "data": {
    "_id": "65a3b1c2d4e5f60718293a4b",
    "name": "Demo sandbox",
    "owner": { "_id": "65f1c4a7c0e4d8f3b2a91234", "name": "Alice" },
    "collaborators": [],
    "phases": [/* ... */],
    "metamodels": [],
    "createdAt": "2026-06-05T11:00:00.000Z",
    "updatedAt": "2026-06-05T11:00:00.000Z"
  }
}
```

### 8.6 `get_project` — not found

**Response (200):**

```json
{ "ActionType": "OK", "data": null }
```

> ⚠️ Note the **200 with `data: null`** — not a 404. The tool must surface this as a successful empty result, not an error.

### 8.7 `create_metamodel` — happy path

**Request** (`POST /user/project/metamodel/add/65a3b1c2d4e5f60718293a4b`):

```json
{ "name": "AV SysML model", "type": 1, "description": "SysML v2 architecture" }
```

**Response (200):**

```json
{
  "ActionType": "OK",
  "data": {
    "_id": "65b1c2d3e4f5061728394a5b",
    "name": "AV SysML model",
    "description": "SysML v2 architecture",
    "type": 1,
    "ePackage": null
  }
}
```

> When `type: 0` (Ecore), the backend auto-creates an `EPackageInstance` and links it. Treat that path as experimental in v1 (the EMF backend is deferred).

### 8.8 `create_metamodel` — missing required field (HTML 500)

The route has no try/catch, so a missing `name` reaches Express's default handler. The response is **HTML**, not JSON, with status 500:

```html
<!DOCTYPE html><html><head><title>Error</title></head><body><pre>ValidationError: Metamodel validation failed: name: Path `name` is required.</pre></body></html>
```

The agent's `PrincipiaClient` must detect non-JSON responses (e.g. content-type sniffing or JSON-parse fall-through) and return `{ error, success: false, status: 500 }` to the model.

### 8.9 `/ai/eol` — `run_eol_sysml` happy path

**Request** (`POST /ai/eol`):

```json
{
  "language": "eol",
  "program": "SysML!SPartDefinition.all.size().println(\"parts: \");",
  "sysmlModelId": "65c1d2e3f405162738495a6b"
}
```

**Response (200):**

```json
{ "output": "parts: 12\n" }
```

### 8.10 `/ai/eol` — Java-side parse error

```json
{
  "language": "eol",
  "program": "this is not eol",
  "sysmlModelId": "65c1d2e3f405162738495a6b"
}
```

**Response (200, error field set):**

```json
{ "output": "Parse error at line 1: unexpected token 'is'", "error": "Parse error at line 1: unexpected token 'is'" }
```

> Java returns `output === error` when the parse/compile fails before any script runs. Treat `error` truthy as a tool failure regardless of HTTP status. (HTTP is also `200` on parser errors — common Epsilon behaviour.)

### 8.11 `/ai/eol` — Java services down

When `java-services` is not reachable, the Node `/ai/eol` proxy bubbles the error:

```json
{ "ActionType": "ERROR", "message": "Java service unreachable" }
```

Status code is **500** in this case (the proxy's try/catch returns 500 on transport failure). The agent's `PrincipiaClient` already handles this via `httpx.HTTPError`.

### 8.12 Auth failure (any v1 endpoint)

When the JWT is missing, malformed, or expired, the auth middleware returns:

```json
{ "ActionType": "ERROR", "message": "Token verification failed" }
```

Status code **401**. The agent must propagate this upward unchanged — the panel re-login flow depends on the 401.

---

## 9. Quick recap for the tool author

1. Tool `name` + `description` + arg descriptions → §6 (verbatim from Isaac).
2. Per-request context block → §7 (verbatim format).
3. Worked JSON to test against → §8.
4. Mode-specific system prompt body → [`prompts/`](prompts/) directory.
5. EOL programming reference appended to non-`default` modes → [`prompts/eol_reference.md`](prompts/eol_reference.md).

Everything above is sufficient to build the v1 agent and its mock without consulting Principia source. If a discrepancy is found during implementation, the running backend is authoritative — fix this doc and the contract together.
