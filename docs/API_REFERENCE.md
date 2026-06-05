# Principia Backend API Reference (for the Isaac Agent Service)

**Audience:** engineers building the `issac` agent service.
**Purpose:** the authoritative, code-audited reference for every backend capability a **v1** agent tool calls. This is the **outbound contract** — the agent reaches Principia *only* through these HTTP endpoints, always forwarding the user's JWT.

> Audited directly from the Node/Express source (`principia_prototype/server/core/`) and the Java Micronaut source (`principia_prototype/java-services/`). Where the live backend and the legacy in-process assistant disagree, the **REST endpoint** is authoritative — the agent calls REST, not the in-process service layer.

> **v1 active scope = ~43 tools (hybrid):** direct REST tools for Projects (3) + FMEA / FMECA / FMEDA (25) + Traceability (13); EOL tools for SysML and GSN (2). See [§7 Complete v1 tool catalogue](#7-complete-v1-tool-catalogue) for the full list with descriptions.

---

## Domain API references

The detailed per-domain audits live in [`api/`](api/):

| Domain | Doc | v1 agent access |
|---|---|---|
| Projects | (in this file, §2) | direct REST (3 tools) |
| **FMEA / FMECA / FMEDA** | [`api/FMEA_API.md`](api/FMEA_API.md) | **direct REST (25 tools)** |
| **Traceability + digital thread** | [`api/TRACEABILITY_API.md`](api/TRACEABILITY_API.md) | **direct REST (13 of 23 routes bound)** |
| SysML v2 (95+ element types, config-driven) | [`api/SYSML_API.md`](api/SYSML_API.md) | via EOL (`run_eol_sysml`) only |
| GSN (Goal Structuring Notation) | [`api/GSN_API.md`](api/GSN_API.md) | via EOL (`run_eol_gsn`) only |
| CAE (Claims-Arguments-Evidence) | [`api/CAE_API.md`](api/CAE_API.md) | none yet (full REST exists) |
| Digital Twin + Modelica/FMU simulation | [`api/DIGITAL_TWIN_API.md`](api/DIGITAL_TWIN_API.md) | none yet (full REST exists) |

**Why hybrid?** SysML and GSN have 100+ element types — binding one tool per route would explode the LLM's tool list past the ~50–100 selection-accuracy boundary. EOL is a single tool that gives the agent full programmatic access to all element types via the Epsilon Object Language (see the [`prompts/eol_reference.md`](prompts/eol_reference.md) appended to the SysML and GSN mode prompts). FMEA + Traceability are narrower, mutation-heavy surfaces where typed argument schemas and atomic per-call semantics matter more — direct REST tools fit them naturally.

Add more direct-REST surfaces later by following the same table-driven pattern (`specs.py` + `make_rest_tool`).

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
- **No-try/catch handlers** (e.g. `getByName`, `getProjectsByOwner/ByCollaborator`) fall through to Express's default handler → **HTML error page, status 500** (not JSON). Defensive parsing required.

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

## 3. FMEA / FMECA / FMEDA (25 tools, direct REST)

The FMEA / FMECA / FMEDA surface is **new in v1** (not in legacy Isaac). Five routers under `/modelling/fmea/...`:

| Prefix | Tools | What it is |
|---|---|---|
| `/modelling/fmea/model` | 8 | FMEA header CRUD + collaborators (cascade-deletes rows on delete) |
| `/modelling/fmea/row` | 9 | Per-row CRUD + bulk ops + reorder + per-row trace shortcuts |
| `/modelling/fmea/component-profile` | 3 | Per-project FIT + failure-mode distributions (drives FMEDA row generation) |
| `/modelling/fmea/review` | 4 | AI Critique runs (4 LLM checks) + per-finding triage |
| `/modelling/fmea/export` | 1 | XLSX / DOCX export (binary) |

**Key shapes** (full audit in [`api/FMEA_API.md`](api/FMEA_API.md)):
- `FMEAModel.analysisKind ∈ {FMEA, FMECA, FMEDA}` configures which row fields are populated and which derived fields are computed (RPN, modeCriticality, singlePointFailureRate).
- **Derived fields are silently stripped from request bodies** and recomputed server-side — agents must never set `rpn`, `revisedRpn`, `modeCriticality`, `singlePointFailureRate`.
- Primary "load everything" endpoint: `GET /modelling/fmea/model/:id/bulk` (header + rows + per-row `traceCount`).
- `list_fmeas` is a **2-call helper** (owner + collaborator merge), mirroring `list_projects`.
- Export is **binary** (`Content-Type: application/vnd.openxmlformats-...`); errors come back as JSON.
- The Review endpoint is **synchronous** — `POST /modelling/fmea/review/` blocks until all 4 LLM checks complete; agents should expect long latency.

See the full tool catalogue in [§7](#7-complete-v1-tool-catalogue) and the detailed audit in [`api/FMEA_API.md`](api/FMEA_API.md).

---

## 4. Traceability + digital thread (13 tools, direct REST)

Cross-model traceability links (model-type-agnostic ObjectId references) plus a V-Model digital-thread report. Mounted under `/modelling/traceability/...`. Full router has 23 routes; v1 binds **13 curated tools** (CRUD + digital thread + element resolution + the core observer ops); the more advanced observer-staleness diff routes are deferred.

**Key shapes** (full audit in [`api/TRACEABILITY_API.md`](api/TRACEABILITY_API.md)):
- A link has `source: ObjectId` + `targets: [ObjectId]` + `projectID`. The two endpoint fields are **untyped** — they may point at any domain collection (`selements`, `sacmelements`, `fmearows`, `eclasses`, `modelicamodels`, `fmumodels`, `digitaltwinmodels`).
- `resolve_elements(ids)` is the **cross-collection id→{type,name} helper** the agent needs to render link endpoints. It probes every domain collection in parallel; FMEA rows resolve as `"<itemLabel> — <failureMode>"`.
- `get_digital_thread(projectID)` returns the rich V-Model coverage report: phase coverage, cross-phase link matrix, and per-link source/target phase classification (9 fixed phases: `requirements_analysis, system_design, subsystem_design, module_design, implementation, inspections, integration, readiness, acceptance`).
- `remove_trace_target` is a **DELETE with a body** that edits the link's `targets` array (NOT a link delete).
- Observer routes (`/:id/observers*`) implement "digital thread watchers" that snapshot a property's value and detect drift over time. v1 binds add/list/remove only; the staleness-check + refresh routes are deferred.

See the full tool catalogue in [§7](#7-complete-v1-tool-catalogue) and the detailed audit in [`api/TRACEABILITY_API.md`](api/TRACEABILITY_API.md).

---

## 5. EOL Execution (`run_eol_sysml`, `run_eol_gsn`)

The agent calls a single **new Node route**; Node proxies to the Java Epsilon service. The agent never calls Java directly and never holds the Java token. This is the primary way the v1 agent reads/operates on SysML and GSN models.

### 5.1 Agent-facing: `POST /ai/eol`
- **Request:** `{ "language": "eol", "program": "<eolScript>", "sysmlModelId"?: "<id>", "gsnModelId"?: "<id>" }`.
- **Routing:** `gsnModelId` present → GSN backend (`/epsilon/gsn`); otherwise SysML backend (`/epsilon/mongodb`), passing `sysmlModelId` through (may be absent → queries all elements).
- **Response:** `{ "output": "<stdout>", "generatedText"?: "<egl only>", "error"?: "<msg>" }`. On success `output` defaults to `"(no output)"` when empty. On error, `{ error, output }` (the Java side sets both to the message).

### 5.2 Underlying Java endpoints (reference; agent does NOT call these directly)
- `POST /epsilon/mongodb` (SysML) — `RunEpsilonMongoDBRequest`: `language` (req), `program` (req), optional `secondProgram`, `connectionString`, `databaseName`, `collectionName` (default `selements`), `modelName` (default `"SysML"` → the `SysML!` prefix), `ownerPackageId`, `sysmlModelId`. The agent sends only `{ language, program, sysmlModelId? }`.
- `POST /epsilon/gsn` (GSN/SACM) — `RunEpsilonGSNRequest`: same shape, `collectionName` default `sacmelements`, `modelName` default `"GSN"` → the `GSN!` prefix, `gsnModelId`.
- **Response DTO `EpsilonExecutionResponse`:** `output` (always set for `eol`; stdout from `println`), `error`, `generatedText` (EGL only), `generatedFiles` (EGX/pinset only). Changes are **persisted to MongoDB** (Mongo-backed model).

### 5.3 EOL scripting conventions (for tool descriptions / prompts)
- **SysML:** use the `SysML!` model prefix, e.g. `SysML!SPartDefinition.all`. `println()` to emit output. `sysmlModelId` scopes to one model; omit → all SysML elements.
- **GSN:** use the `GSN!` prefix, e.g. `GSN!Goal.all` (GSN + SACM elements). `gsnModelId` scopes; omit → all.
- The agent should always pass the current model id when one is in context (the system prompt enforces this). Only `println()` output reaches `output`; plain `eol` never populates `generatedText`.

---

## 6. Quick map: tool group → endpoint base

| Group | Tools | Endpoint base |
|---|---|---|
| Projects | 3 | `/user/project/...` |
| FMEA Model | 8 | `/modelling/fmea/model/...` |
| FMEA Row | 9 | `/modelling/fmea/row/...` |
| FMEA Component Profile | 3 | `/modelling/fmea/component-profile/...` |
| FMEA Review | 4 | `/modelling/fmea/review/...` |
| FMEA Export | 1 | `/modelling/fmea/export/...` |
| Traceability | 13 | `/modelling/traceability/...` |
| EOL | 2 | `/ai/eol` (Node) → Java `/epsilon/mongodb` \| `/epsilon/gsn` |

**Per-tool name + description + endpoint + argument schema:** see [§7 Complete v1 tool catalogue](#7-complete-v1-tool-catalogue) below.

---

## 7. Complete v1 tool catalogue

This is the **canonical list of all ~43 v1 tools** the LLM sees. Build the `TOOL_SPECS` table in `app/tools/specs.py` from this catalogue.

**Convention:**
- **Tool name** is the LLM-visible identifier.
- **Description** is the LLM-visible string (concise, action-oriented, mentions what's returned).
- **Endpoint** is the Principia REST route the tool calls.
- **Args** lists the arguments the LLM provides (`*` = required). `userId` / `projectId` / `fmeaId` etc. are injected from per-request context where they correspond to the current context (`req.userId`, `req.currentProjectId`); otherwise the LLM provides them.

### 7.1 Projects (3 tools, from `AIService.js` legacy descriptions)

| Tool | Description | Endpoint | Args |
|---|---|---|---|
| `create_project` | Creates a new project with the given name and optional description. Returns the created project with its ID. | `POST /user/project/add/{userId}` | `userId*` (context), `name*`, `description` |
| `list_projects` | Lists all projects owned by or shared with the current user. Returns an array of projects. | (2 calls: owner + collaborator) | `userId*` (context) |
| `get_project` | Gets detailed information about a specific project by its ID or name. | `GET /user/project/get/{projectId}` \| `getByName/{projectName}` | `projectId`, `projectName` (one required) |

### 7.2 FMEA Model (8 tools)

| Tool | Description | Endpoint | Args |
|---|---|---|---|
| `create_fmea` | Creates a new FMEA / FMECA / FMEDA model document. Returns the created model. | `POST /modelling/fmea/model/` | `name*`, `description`, `analysisKind` (`FMEA\|FMECA\|FMEDA`), `subjectElement`, `linkedSysmlModel`, `ratingScheme` |
| `get_fmea` | Gets an FMEA header (no rows). | `GET /modelling/fmea/model/{id}` | `id*` |
| `get_fmea_bulk` | Gets an FMEA header AND all its rows (sorted by row order, each row stamped with traceCount). The primary "load everything" call. | `GET /modelling/fmea/model/{id}/bulk` | `id*` |
| `list_fmeas` | Lists all FMEAs owned by or shared with the current user. Returns an array. | (2 calls: owner + collaborator) | `userId*` (context) |
| `update_fmea` | Updates safe fields on an FMEA header (name, description, analysisKind, subjectElement, linkedSysmlModel, ratingScheme). Cannot change owner, rows, elementId, or id. | `PUT /modelling/fmea/model/{id}` | `id*`, `patch*` (object) |
| `add_fmea_collaborator` | Adds a collaborator to an FMEA (idempotent). | `PUT /modelling/fmea/model/{id}/addcollaborator` | `id*`, `userId*` |
| `remove_fmea_collaborator` | Removes a collaborator from an FMEA. | `DELETE /modelling/fmea/model/{id}/removecollaborator/{userId}` | `id*`, `userId*` |
| `delete_fmea` | Deletes an FMEA and cascades — removes every row, then deletes the header. Idempotent (returns null if already gone). | `DELETE /modelling/fmea/model/{id}` | `id*` |

### 7.3 FMEA Rows (9 tools)

| Tool | Description | Endpoint | Args |
|---|---|---|---|
| `create_fmea_row` | Creates one FMEA row. Derived fields (rpn, revisedRpn, modeCriticality, singlePointFailureRate) are computed server-side and must not be set. | `POST /modelling/fmea/row/` | `fmeaModel*`, `rowOrder*`, plus any FMEARow fields |
| `bulk_create_fmea_rows` | Inserts many rows into one FMEA in a single round-trip. Each row's elementId is regenerated server-side. | `POST /modelling/fmea/row/bulk-create` | `fmeaModel*`, `rows*` (array) |
| `bulk_update_fmea_rows` | Applies many per-row patches in a single round-trip. Rows that don't exist are silently skipped. Returns the rows actually updated. | `POST /modelling/fmea/row/bulk-update` | `entries*` (array of `{id, fields}`) |
| `update_fmea_row` | Updates one FMEA row. Derived fields are recomputed; restricted fields silently stripped. | `PUT /modelling/fmea/row/{id}` | `id*`, `fields*` (object) |
| `set_fmea_row_order` | Reorders one row by setting its rowOrder. Other rows shift to keep the user-visible order consistent. | `PUT /modelling/fmea/row/{id}/order` | `id*`, `newOrder*` |
| `delete_fmea_row` | Deletes one row and pulls its id from FMEAModel.rows. Does NOT auto-delete inbound traceability links. | `DELETE /modelling/fmea/row/{id}` | `id*` |
| `get_fmea_row_traces` | Lists every traceability link touching this row, in both directions, with the other endpoint resolved to {id, type, name}. | `GET /modelling/fmea/row/{id}/traces` | `id*` |
| `add_fmea_row_trace` | Appends a target to this row's outgoing trace doc (creates the doc on first call; idempotent). | `POST /modelling/fmea/row/{id}/traces` | `id*`, `targetId*`, `projectId*` |
| `remove_fmea_row_trace` | Pulls a target from the row's outgoing trace doc. The trace doc is auto-deleted when its last target is removed. | `DELETE /modelling/fmea/row/{id}/traces/{targetId}` | `id*`, `targetId*` |

### 7.4 FMEA Component Profile (3 tools)

The per-project reliability library: FIT failure rate + weighted failure-mode distribution per SysML SPartDefinition. Drives FMEDA row generation.

| Tool | Description | Endpoint | Args |
|---|---|---|---|
| `list_component_profiles` | Lists all component reliability profiles for the project. | `GET /modelling/fmea/component-profile/?projectId={projectId}` | `projectId*` (context) |
| `upsert_component_profiles` | Upserts many component profiles in one call. If any failure-mode distribution is invalid (doesn't sum to 1), returns 400 with `data.offenders[]` pinpointing the bad entries. | `POST /modelling/fmea/component-profile/upsert-batch` | `projectId*` (context), `entries*` (array of `{partDefinition, fit, failureModes}`) |
| `delete_component_profile` | Deletes one component profile by id. | `DELETE /modelling/fmea/component-profile/{id}` | `id*` |

### 7.5 FMEA Review (4 tools)

AI Critique runs (4 LLM checks: coverage, mitigation, evidenceGap, causeEffect). Findings are persisted and dedup'd against dismissed-finding fingerprints across runs.

| Tool | Description | Endpoint | Args |
|---|---|---|---|
| `start_fmea_review` | Starts a new AI Critique review of an FMEA (4 LLM checks). SYNCHRONOUS — blocks until all checks complete. Returns the persisted review with findings. | `POST /modelling/fmea/review/` | `fmeaId*` |
| `list_fmea_reviews` | Lists past reviews of an FMEA, newest first. | `GET /modelling/fmea/review/?fmeaId={fmeaId}` | `fmeaId*` |
| `get_fmea_review` | Gets one review (with all embedded findings) by id. | `GET /modelling/fmea/review/{id}` | `id*` |
| `set_fmea_finding_status` | Marks one finding as accepted, dismissed, or pending. Dismissed-finding fingerprints are remembered across future reviews. | `PATCH /modelling/fmea/review/{reviewId}/finding/{findingId}` | `reviewId*`, `findingId*`, `status*` (`accepted\|dismissed\|pending`) |

### 7.6 FMEA Export (1 tool)

| Tool | Description | Endpoint | Args |
|---|---|---|---|
| `export_fmea` | Exports an FMEA to XLSX or DOCX. Returns a downloadable file. | `GET /modelling/fmea/export/{id}?format={xlsx\|docx}` | `id*`, `format*` (`xlsx\|docx`) |

> The response body is **binary** (the file). The agent's PrincipiaClient should detect non-JSON content-types and surface a download handle rather than try to parse the body.

### 7.7 Traceability (13 tools)

Cross-model links (untyped ObjectId references between any two entities in any domain collection), with the digital-thread report layered on top. Full router has 23 routes; v1 binds the 13 below; the advanced observer-staleness diff routes are deferred.

| Tool | Description | Endpoint | Args |
|---|---|---|---|
| `add_trace` | Creates a traceability link from one source element to one or more targets in a project. | `POST /modelling/traceability/add` | `source*`, `targets*` (array), `projectID*`, `name`, `description` |
| `get_trace` | Gets one traceability link by id. | `GET /modelling/traceability/get/{id}` | `id*` |
| `list_traces_by_project` | Lists all traceability links in a project. | `GET /modelling/traceability/getByProject/{projectID}` | `projectID*` (context) |
| `list_traces_by_source` | Lists all traceability links where the given element is the source. | `GET /modelling/traceability/getBySource/{source}` | `source*` |
| `list_traces_by_target` | Lists all traceability links where the given element is among the targets. | `GET /modelling/traceability/getByTarget/{targetID}` | `targetID*` |
| `list_traces_by_entity` | Returns links where the given element appears as source AND as target. Shape: `{asSource, asTarget}`. | `GET /modelling/traceability/getByEntity/{entityID}` | `entityID*` |
| `get_digital_thread` | Returns the V-Model digital-thread report for a project: phase coverage, cross-phase link matrix, and per-link source/target phase classification. | `GET /modelling/traceability/digitalThread/{projectID}` | `projectID*` (context) |
| `update_trace` | Updates safe fields on a traceability link (name, description, source, targets). projectID is not updatable. Returns the updateOne result, not the document. | `PUT /modelling/traceability/update/{id}` | `id*`, `patch*` (object) |
| `add_trace_target` | Adds a target to a traceability link (idempotent via $addToSet). | `PUT /modelling/traceability/addTarget/{id}` | `id*`, `targetID*` |
| `remove_trace_target` | Removes a target from a traceability link. NOTE: this is a DELETE-with-body that only edits the targets array — does NOT delete the link itself. | `DELETE /modelling/traceability/removeTarget/{id}` | `id*`, `targetID*` |
| `resolve_elements` | Resolves a batch of element IDs to their {type, name} across all domain collections (SysML, GSN/CAE, FMEA, Ecore, Modelica, FMU, Digital Twin parts). Essential for rendering trace endpoints to humans. | `POST /modelling/traceability/resolveElements` | `ids*` (array of element id strings) |
| `delete_trace` | Deletes one traceability link by id and pulls it from the project's traceability_models. | `DELETE /modelling/traceability/delete/{id}` | `id*` |
| `delete_traces_by_entity` | Deletes every traceability link that has the given element as source OR as a target. Returns `{deletedAsSource, deletedAsTarget}`. | `DELETE /modelling/traceability/deleteByEntity/{entityID}` | `entityID*` |

### 7.8 EOL (2 tools, from `AIService.js` legacy descriptions)

| Tool | Description | Endpoint | Args |
|---|---|---|---|
| `run_eol_sysml` | Executes an EOL (Epsilon Object Language) script against the current SysML v2 model in MongoDB. Use this to query, create, modify, or delete SysML model elements. The script output (from println statements) is returned. Changes are persisted to MongoDB after execution. | `POST /ai/eol` (gsnModelId absent) | `eolScript*` (use `SysML!` prefix, e.g. `SysML!SPartDefinition.all`), `sysmlModelId` (context) |
| `run_eol_gsn` | Executes an EOL (Epsilon Object Language) script against the current GSN (Goal Structuring Notation) model in MongoDB. Use this to query, create, modify, or delete GSN/SACM elements. The script output (from println statements) is returned. Changes are persisted to MongoDB after execution. | `POST /ai/eol` (gsnModelId present) | `eolScript*` (use `GSN!` prefix, e.g. `GSN!Goal.all`), `gsnModelId` (context) |

For full EOL programming reference (S-prefix convention, syntax essentials, type hierarchy), see [`prompts/eol_reference.md`](prompts/eol_reference.md).

---

## 8. Context block format (injected per request)

Every `/ai/chat` request includes optional context fields (`userId`, `currentProjectId`, `currentDsmId`, `currentSysmlModelId`, `currentGsnModelId`). The agent renders these into a **"Current Context"** block that is appended to the mode prompt as part of the system message. The legacy renderer (in `AIService.js` lines ~700–740) builds the block exactly as below — **match this format verbatim** so the LLM behaviour matches Isaac.

```
## Current Context
User ID: <userId>
Current Project ID: <currentProjectId>                       ← omit line when null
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

This block goes into `_context_info()` in `app/routers/chat.py` (Task 9 Step 3 of the plan). Replace the plan's placeholder body with this format.

---

## 9. Concrete request / response examples

The shapes in §2–5 are written declaratively. The examples below are full JSON bodies a tool author can paste into curl to exercise the contract — and the mock author can return verbatim to keep test traffic realistic.

### 9.1 `/ai/chat` — agent inbound contract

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
  "currentDsmId": null,
  "currentSysmlModelId": null,
  "currentGsnModelId": null
}
```

**Notes**
- `conversationHistory` items use the OpenAI-style `{role, content}` shape (`role` ∈ `user|assistant`). LangChain message coercion is the agent's responsibility, not the caller's.
- `mode` ∈ `default | domain-model | requirement | state-machine | gsn` (kebab-case, exactly as the prompt selector keys in `prompts/select.py`).
- `threadId` is the LangGraph checkpointer key. Convention: `thread-<userId>-<initial timestamp ms>`. The agent must accept any string the caller chose — do not validate format.
- All four `current*Id` fields are optional and may be `null` or omitted entirely.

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

### 9.2 `create_project` — happy path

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

### 9.3 `create_project` — duplicate name (400)

**Response:**

```json
{ "ActionType": "ERROR", "message": "Project name already exists for this owner" }
```

### 9.4 `list_projects` — happy path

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

### 9.5 `get_project` — happy path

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

### 9.6 `get_project` — not found

**Response (200):**

```json
{ "ActionType": "OK", "data": null }
```

> ⚠️ Note the **200 with `data: null`** — not a 404. The tool must surface this as a successful empty result, not an error.

### 9.7 `/ai/eol` — `run_eol_sysml` happy path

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

### 9.8 `/ai/eol` — Java-side parse error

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

### 9.9 `/ai/eol` — Java services down

When `java-services` is not reachable, the Node `/ai/eol` proxy bubbles the error:

```json
{ "ActionType": "ERROR", "message": "Java service unreachable" }
```

Status code is **500** in this case (the proxy's try/catch returns 500 on transport failure). The agent's `PrincipiaClient` already handles this via `httpx.HTTPError`.

### 9.10 Auth failure (any v1 endpoint)

When the JWT is missing, malformed, or expired, the auth middleware returns:

```json
{ "ActionType": "ERROR", "message": "Token verification failed" }
```

Status code **401**. The agent must propagate this upward unchanged — the panel re-login flow depends on the 401.

---

## 10. Quick recap for the tool author

1. Per-tool `name` + `description` + endpoint + args → §7 (the complete v1 tool catalogue).
2. Per-request context block → §8 (verbatim format).
3. Worked JSON to test against → §9.
4. Mode-specific system prompt body → [`prompts/`](prompts/) directory.
5. EOL programming reference appended to non-`default` modes → [`prompts/eol_reference.md`](prompts/eol_reference.md).
6. Detailed per-domain audits for FMEA + Traceability → [`api/FMEA_API.md`](api/FMEA_API.md), [`api/TRACEABILITY_API.md`](api/TRACEABILITY_API.md).

Everything above is sufficient to build the v1 agent and its mock without consulting Principia source. If a discrepancy is found during implementation, the running backend is authoritative — fix this doc and the contract together.
