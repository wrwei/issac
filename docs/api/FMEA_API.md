> **Provenance:** Audited 2026-06-05 (read-only) from the Principia Node backend source. Reference for building agent tools against the FMEA / FMECA / FMEDA subsystem. See `../API_REFERENCE.md`.

# FMEA / FMECA / FMEDA Subsystem — REST API Documentation

## 1. Overview & Conventions

### Base prefixes

Five FMEA routers, each mounted under its own prefix in `server/app.js`:

| Prefix | Router | Purpose |
|---|---|---|
| `/modelling/fmea/model` | `FMEAModelRouter` | FMEA header / container CRUD + collaborators + spreadsheet snapshot |
| `/modelling/fmea/row` | `FMEARowRouter` | Per-row CRUD, bulk ops, ordering, traces |
| `/modelling/fmea/component-profile` | `FMEAComponentProfileRouter` | Per-project component reliability library (FIT + failure-mode distribution) |
| `/modelling/fmea/export` | `FMEAExportRouter` | XLSX / DOCX export (binary stream) |
| `/modelling/fmea/review` | `FMEAReviewRouter` | AI Critique review runs + per-finding triage |

Every path string in this document is the **full callable path** (prefix + sub-route).

### Authentication (global JWT)

All five routers apply `authMiddleware` via `router.use(authMiddleware)`. Send `Authorization: Bearer <userJWT>` on every request. `DEBUG_MODE=true` bypasses (dev only). Auth failures propagate as `401`.

### Response envelope

All endpoints return:
- **Success (200):** `{ "ActionType": "OK", "data": <payload> }`
- **Error:** `{ "ActionType": "ERROR", "message": "<msg>" }`
  - `400` for missing required fields and validation errors (e.g. `bulkCreate` empty rows, `upsertBatch` invalid distributions)
  - `404` for missing entities (`FMEAExport`, `FMEAReview/getById`)
  - `413` for `FMEAExport` row-cap exceeded (`ROW_CAP_EXCEEDED`)
  - `500` for unhandled exceptions (controllers wrap most service calls in try/catch)

The **export** endpoint diverges from the envelope when the response is binary — see §6.

### Three analysis kinds in one schema

`FMEAModel.analysisKind ∈ { "FMEA", "FMECA", "FMEDA" }` configures **which row fields are populated and which derived fields the service computes**. The row schema (`FMEARow`) carries union of all three. The service stamps derived fields on every create/update — client-supplied values for `rpn`, `revisedRpn`, `modeCriticality`, `singlePointFailureRate` are **silently stripped and recomputed**, so corruption is impossible by construction.

| Kind | Required row inputs | Derived fields |
|---|---|---|
| FMEA | `severity`, `occurrence`, `detection` | `rpn = S × O × D`, `revisedRpn` (when revised S/O/D present) |
| FMECA | FMEA inputs + `failureModeRatio` (αm), `failureEffectProbability` (βm), `failureRate` (λp), `missionPhaseTime` (t) | `modeCriticality = αm·βm·λp·t` |
| FMEDA | FMEA inputs + `safetyRelated`, `safetyMechanism`, `smCoverage`, `failureRate` | `singlePointFailureRate` (computed from λp and coverage) |

### Identity convention

Both `FMEAModel` and `FMEARow` carry an `elementId` (UUID, unique) **alongside** the MongoDB `_id`. The `elementId` matches the OMG-style identity convention used by SysML v2 (`SElement.elementId`) so FMEA elements can participate in cross-model traceability links. Always reference rows by `_id` in API calls; `elementId` is for cross-model identity only.

---

## 2. FMEA Model header (`/modelling/fmea/model`)

The FMEA / FMECA / FMEDA container. Owns rows by reference (rows live in their own collection `fmearows`).

### 2.1 Schema (`FMEAModel`)

| Field | Type | Required | Notes |
|---|---|---|---|
| `elementId` | String | yes (auto) | UUID, unique |
| `name` | String | **yes** | |
| `description` | String | no | default `""` |
| `owner` | ObjectId(User) | **yes** | from JWT-authenticated user; **never set in body** |
| `collaborators` | [ObjectId(User)] | no | |
| `analysisKind` | enum `FMEA\|FMECA\|FMEDA` | no | default `"FMEA"` |
| `subjectElement` | ObjectId(SElement) | no | optional SysML v2 anchor for what the FMEA is about |
| `linkedSysmlModel` | ObjectId(Model) | no | Model wrapper id (NOT the underlying SysMLModel `_id`) — its Parts + Items populate the Item-column picker |
| `ratingScheme` | `{min, max, levelLabels?}` | no | default `{min:1, max:10, levelLabels:null}` |
| `rows` | [ObjectId(FMEARow)] | no | maintained by row-CRUD endpoints in user-visible order; do not patch directly |
| `spreadsheetSnapshot` | Mixed | no | opaque editor-state blob (positions, widths, frozen panes, etc.) |
| `approvalStatus` | enum `draft\|in_review\|approved\|released\|superseded` | no | **IEC 60812 §5.11 / ISO 26262 §6** state-machine state. Defaults to `draft`. Mutated only via `POST /:id/transition`. (Phase 9d-2, 2026-06-05) |
| `approvalEvents` | `[{ transitionedAt, transitionedBy, fromState, toState, comment, snapshot }]` | no | Append-only audit trail of state transitions, with an immutable snapshot of the FMEA header at each transition. Mutated only via `POST /:id/transition`. |
| `previousRevisionId` | ObjectId(FMEAModel)\|null | no | **Phase 9d-4** — set when this FMEA was created via `POST /:id/new-revision` from an older released FMEA; points back at the source. `null` on the original (first) revision. Forms a one-way linked list of revisions. |
| `safetyTarget` | `{ standard, level, hft, route }` | no | **Phase 9c** — FMEDA element-level safety integrity target. `standard ∈ {IEC_61508, ISO_26262, null}`; `level` is `SIL_1..4` / `ASIL_QM/A/B/C/D`; `hft` is Hardware Fault Tolerance 0/1/2 (IEC 61508); `route` is `1H`/`2H` (IEC 61508). Null sub-fields are acceptable; null `standard` means no target (metrics computed informationally). Mutated only via `PUT /:id/safety-target`. |
| `fmedaMetrics` | `{ lambdaTotal, lambdaSafetyRelated, lambdaSD, lambdaSU, lambdaDD, lambdaDU, lambdaSPF, lambdaLF, sff, spfm, lfm, pfh, pfdAvg, pmhf, meetsTarget, computedAt }` | no | **Phase 9c, server-derived.** λ-values in failures-per-10⁹-hours (FIT); ratios are 0..1. Auto-recomputed by `FMEDAAggregateService.recomputeForModel(fmeaId)` whenever an FMEDA row changes, when the safetyTarget changes, or via the explicit `POST /:id/recompute-metrics`. All fields null on non-FMEDA models. `meetsTarget` is true/false/null per `evaluateAgainstTarget` against the current `safetyTarget`. Never accept client-supplied values. |

> **Read-only enforcement (Phase 9d-3, 2026-06-05):** when `approvalStatus` is `released` or `superseded`, **every write to the FMEA AND to its rows is rejected with HTTP 400** and a message of the form `"FMEA is in 'released' state and is read-only. Transition to 'superseded' to retire it and create a new revision."` The only mutation still allowed is `POST /:id/transition` itself (so `released → superseded` remains reachable). Reads (`GET /:id`, `/:id/bulk`, `/:id/history`, `/:id/approval-events`, row reads, trace reads) are always allowed.

### 2.2 Routes

| # | Method | Path | Purpose |
|---|---|---|---|
| 1 | POST | `/modelling/fmea/model/` | Create — `owner` injected from JWT; body = any of name/description/analysisKind/subjectElement/linkedSysmlModel/ratingScheme. Missing JWT user → `401 "auth required"`. |
| 2 | GET | `/modelling/fmea/model/:id` | Header only (no rows). |
| 3 | GET | `/modelling/fmea/model/:id/bulk` | Header + all rows (sorted by `rowOrder` asc), each row stamped with transient `traceCount` (count of traceability links touching the row as source or target). **The primary "load everything" endpoint** for the editor. |
| 4 | GET | `/modelling/fmea/model/getbyowner/:userId` | FMEAs where `owner === userId`. |
| 5 | GET | `/modelling/fmea/model/getbycollaborator/:userId` | FMEAs where `collaborators` contains `userId`. |
| 6 | PUT | `/modelling/fmea/model/:id` | Patch safe fields. **Never** changes `_id`, `elementId`, `owner`, `rows`, `createdAt`, `updatedAt` (silently stripped). |
| 7 | PUT | `/modelling/fmea/model/:id/spreadsheet-snapshot` | Body `{ snapshot }` — opaque editor state. |
| 8 | PUT | `/modelling/fmea/model/:id/addcollaborator` | Body `{ userId }`. Idempotent via `$addToSet`. |
| 9 | DELETE | `/modelling/fmea/model/:id/removecollaborator/:userId` | `$pull`. |
| 10 | DELETE | `/modelling/fmea/model/:id` | **Cascading delete:** drops every row in `fmearows`, pulls the id from any Project's `fmeaModels[]`, then deletes the header. Idempotent (returns `null` if already gone). |
| 10a | POST | `/modelling/fmea/model/:id/transition` | Body `{ to, comment? }`. Transition the approval state machine. State machine: `draft → in_review → approved → released → superseded`; backward `in_review → draft` and `approved → in_review` allowed for revisions. `400` on illegal transition, `404` on missing FMEA. Appends an `approvalEvents[]` entry with snapshot. (Phase 9d-2, 2026-06-05) |
| 10b | GET | `/modelling/fmea/model/:id/approval-events` | Returns the `approvalEvents[]` audit trail in chronological order. `404` on missing FMEA. |
| 10c | POST | `/modelling/fmea/model/:id/new-revision` | **Fork mechanic.** Creates a new FMEA in `draft` state that copies the source's header (name, description, owner, collaborators, analysisKind, subjectElement, linkedSysmlModel, ratingScheme) and all rows (with fresh `elementId`s and an opening revision-history entry per row), sets the new doc's `previousRevisionId` to the source `_id`, transitions the source from `released → superseded` with a comment naming the new revision, and adds the new revision into any Project's `fmeaModels[]` that referenced the source. Requires source to be in `released` state — throws `400` otherwise. Returns the new FMEA document. (Phase 9d-4, 2026-06-05) |
| 10d | PUT | `/modelling/fmea/model/:id/safety-target` | Body `{ standard?, level?, hft?, route? }`. Sets the FMEDA safety integrity target (partial updates merge onto the existing target). Triggers a recompute of `fmedaMetrics` so `meetsTarget` reflects the new target. Returns the updated FMEA. `404` on missing FMEA. (Phase 9c, 2026-06-05) |
| 10e | POST | `/modelling/fmea/model/:id/recompute-metrics` | Force-recompute the FMEDA aggregates from the current rows. Returns the fresh metrics object. `404` when the FMEA does not exist OR `analysisKind !== 'FMEDA'`. (Phase 9c, 2026-06-05) |

### 2.3 Listing all of a user's FMEAs (mirror of Projects)

There is **no `/list` endpoint**. The "all my FMEAs" view requires the same two-call pattern as Projects:

```
GET /modelling/fmea/model/getbyowner/:userId
GET /modelling/fmea/model/getbycollaborator/:userId
```

Merge and de-dupe by `_id` client-side.

---

## 3. FMEA Rows (`/modelling/fmea/row`)

One row per analysis line: item + function + failure mode + effect + cause + controls + S/O/D + RPN + action arc (+ FMECA/FMEDA extras).

### 3.1 Schema (`FMEARow`)

| Field | Type | Notes |
|---|---|---|
| `elementId` | String | UUID, unique, OMG-style identity |
| `fmeaModel` | ObjectId(FMEAModel) | **required**, indexed |
| `rowOrder` | Number | **required**, user-visible position |
| `itemElement` | ObjectId(SElement) | optional SysML Part/Item anchor |
| `itemLabel` | String | display label (used by traceability `resolveElements` as `"<itemLabel> — <failureMode>"`) |
| `function`, `failureMode`, `cause` | String | core FMEA cells |
| `effect` | String | **derived** when any of the 3-level structured effect fields below are non-empty (joined as `"Local: x \| Higher: y \| End: z"`). Preserved as-is for legacy rows / one-shot legacy imports where the structured fields are empty. Never accept a client-supplied value when structured fields are populated. |
| `effectLocal`, `effectNextHigher`, `effectEnd` | String | **IEC 60812 §5.6** three-level effects. Local = on the item; Next-higher = on parent assembly; End = on system / mission. Added in Phase 9a (2026-06-05). Recommended for new rows; back-compat path keeps the legacy `effect` field. |
| `currentControls` | String | **derived** when either of the structured controls fields below are non-empty (joined as `"Prevention: x \| Detection: y"`). Same preserve-on-empty back-compat rule as `effect`. |
| `preventionControls`, `detectionControls` | String | **AIAG-VDA 2019** controls split. Prevention controls justify the Occurrence rating; detection controls justify the Detection rating. Added in Phase 9b (2026-06-05). Recommended for new rows; back-compat path keeps the legacy `currentControls` field. |
| `revisionHistory` | `[{ revisedAt, revisedBy, changeKind, fieldsChanged, diff, rationale }]` | **IEC 60812 §5.11 / ISO 26262 §6** append-only audit trail. One entry per create/update event that went through an actor-aware service call. Delete is captured via the activity log (deferred follow-up). See [§3.4 retrieval](#34-row-revision-history) and [§8 schema](#5-fmea-model-header-modellingfmeamodel) (Phase 9d-1, 2026-06-05). |
| `severity`, `occurrence`, `detection` | Number\|null | per-row ratings within the model's `ratingScheme` |
| `rpn` | Number\|null | **derived** = S × O × D |
| `recommendedAction`, `responsibility`, `actionTaken` | String | action arc (responsibility is free-text in v1) |
| `targetDate` | Date\|null | |
| `revisedSeverity`, `revisedOccurrence`, `revisedDetection` | Number\|null | post-action ratings |
| `revisedRpn` | Number\|null | **derived** |
| `failureModeRatio` (αm), `failureEffectProbability` (βm), `failureRate` (λp), `missionPhaseTime` (t) | Number\|null | FMECA inputs |
| `modeCriticality` (Cm) | Number\|null | **derived** = αm·βm·λp·t |
| `safetyRelated` | Boolean\|null | FMEDA |
| `safetyMechanism` | String | FMEDA |
| `smCoverage` | Number\|null | FMEDA, 0..1 |
| `singlePointFailureRate` | Number\|null | FMEDA **derived** |
| `failureCategory` | enum `SD\|SU\|DD\|DU\|null` | **Phase 9c** — FMEDA four-way failure classification (Safe-Detected / Safe-Undetected / Dangerous-Detected / Dangerous-Undetected). Feeds `FMEDAAggregateService.computeMetrics` for element-level SFF / SPFM / LFM / PMHF aggregation. Independent of `smCoverage` (which describes the mechanism's diagnostic strength but does not itself classify the mode). |
| `notes` | String | |

### 3.2 Routes

| # | Method | Path | Purpose |
|---|---|---|---|
| 11 | POST | `/modelling/fmea/row/` | Create one row. Body = any FMEARow fields except the derived four (silently stripped). Service runs `recomputeDerived` before insert. `400` on validation errors. |
| 12 | POST | `/modelling/fmea/row/bulk-create` | Body `{ fmeaModel, rows: [...] }`. Single round-trip insertMany + single `$push` of new `_id`s into FMEAModel.rows. Each row's `elementId` is **always regenerated** server-side (client-supplied `elementId` / `_id` / `fmeaModel` / derived fields are stripped). `400` on missing `fmeaModel` or empty `rows`. |
| 13 | POST | `/modelling/fmea/row/bulk-update` | Body `{ entries: [{ id, fields }, ...] }` (also accepts a bare array). For each entry, merge `fields`, recompute derived, save. Rows that don't exist are silently skipped. Returns the list of rows actually updated. |
| 14 | PUT | `/modelling/fmea/row/:id` | Patch one row. Derived fields recomputed; restricted fields (`_id`, `elementId`, `fmeaModel`) silently stripped. |
| 15 | PUT | `/modelling/fmea/row/:id/order` | Body `{ newOrder }`. Reorder one row; other rows shift to keep the user-visible order consistent. |
| 16 | DELETE | `/modelling/fmea/row/:id` | Delete one row and pull its `_id` from FMEAModel.rows. |

### 3.3 Row-level traceability (`:id/traces`)

These routes are **wrappers around** `/modelling/traceability/*` (see `TRACEABILITY_API.md`) that simplify the per-row digital-thread workflow.

| # | Method | Path | Purpose |
|---|---|---|---|
| 17 | GET | `/modelling/fmea/row/:id/traces` | All traces touching the row, in both directions, with the other endpoint resolved to `{ id, type, name }`. Shape: `[{ traceId, direction: 'outgoing'\|'incoming', element }]`. |
| 18 | POST | `/modelling/fmea/row/:id/traces` | Body `{ targetId, projectId }`. Appends `targetId` to the **row's own outgoing trace doc** (one trace per row, `source = rowId`). Creates the trace doc on first call; idempotent via `$addToSet`. `400` on missing params. |
| 19 | DELETE | `/modelling/fmea/row/:id/traces/:targetId` | Pulls `targetId` from the row's trace doc. **If the doc becomes empty, the trace doc itself is deleted** (so empty traces never linger). |

### 3.4 Row revision history (Phase 9d-1)

| # | Method | Path | Purpose |
|---|---|---|---|
| 19a | GET | `/modelling/fmea/row/:id/history` | Returns the row's append-only `revisionHistory[]` array (per IEC 60812 §5.11 / ISO 26262 §6). Each entry: `{ revisedAt, revisedBy (User _id), changeKind: 'create'\|'update', fieldsChanged[], diff: { field: { from, to } }, rationale }`. Empty array for rows created before Phase 9d-1 or seeded without an actor. |

Write side: revision entries are appended **only** when the controller passes an actor — i.e. when the request is authenticated. The actor's `userId` populates `revisedBy`; an optional `rationale` may be passed via the request body's `_rationale` field or the `X-FMEA-Rationale` header. No-op updates (patch where every field equals the existing value) do not append an entry.

> **Implementation detail:** the row owns at most one trace doc (with `source = rowId`); incoming traces from other elements are read but not managed here. To create an *incoming* trace to a row, the other end must POST to its own `/traces` endpoint or use the generic `/modelling/traceability/add` route.

---

## 4. Component Profile (`/modelling/fmea/component-profile`)

Per-project reliability data for a SysML `SPartDefinition`: the type's FIT failure rate and a weighted distribution of failure modes. Used by the **FMEDA row-generation flow** to expand one row per `(SPartUsage × failure mode)`.

### 4.1 Schema (`FMEAComponentProfile`)

| Field | Type | Notes |
|---|---|---|
| `project` | ObjectId(Project) | required, indexed |
| `partDefinition` | ObjectId(SElement) | required, must be an `SPartDefinition` |
| `fit` | Number | failures in 10⁹ device-hours; default `null` |
| `failureModes` | `[{ name, distribution }]` | `distribution` is a fraction 0..1; sum across entries should equal 1 (service validates) |

Unique index on `(project, partDefinition)` — one profile per (project, part type) pair.

### 4.2 Routes

| # | Method | Path | Purpose |
|---|---|---|---|
| 20 | GET | `/modelling/fmea/component-profile/?projectId=...` | List all profiles for the project (`projectId` is a **query param**, not a path param). |
| 21 | POST | `/modelling/fmea/component-profile/upsert-batch` | Body `{ projectId, entries: [{ partDefinition, fit, failureModes }, ...] }`. Upsert many in one round-trip. **`400` with `{ data: { offenders: [...] } }`** if any entry has invalid failure-mode distributions (e.g. don't sum to 1) — the offenders list pinpoints which entries failed. |
| 22 | DELETE | `/modelling/fmea/component-profile/:id` | Delete one profile by `_id`. |

---

## 5. AI Critique Review (`/modelling/fmea/review`)

Per-FMEA AI review runs. The service (`FMEACritiqueService`) launches 4 checks (`coverage`, `mitigation`, `evidenceGap`, `causeEffect`) against Anthropic Claude via tool_use, persists findings, and de-duplicates against past dismissed-finding fingerprints so re-runs don't re-surface noise.

### 5.1 Schema (`FMEAReview`)

| Field | Type | Notes |
|---|---|---|
| `fmeaModel` | ObjectId(FMEAModel) | required, indexed |
| `requestedBy` | ObjectId(User) | from JWT user |
| `startedAt`, `finishedAt` | Date | |
| `status` | enum `running\|complete\|failed` | |
| `modelVersion` | String | Anthropic model id (e.g. `claude-opus-4-7`) at run time |
| `tokenUsage` | `{ input, output, total, capped }` | aggregated across all 4 checks |
| `errorMessage` | String\|null | top-level failure |
| `perCheckErrors` | Mixed | per-check failure map `{ coverage?: msg, mitigation?: msg, ... }` |
| `findings` | `[Finding]` | embedded; see below |

`Finding` schema (each finding is one row in the review pane):

| Field | Type | Notes |
|---|---|---|
| `check` | enum `coverage\|mitigation\|evidenceGap\|causeEffect` | |
| `targetRow` | ObjectId(FMEARow)\|null | the row the finding is about (or `null` for whole-model findings) |
| `targetPart` | ObjectId(SElement)\|null | the SysML Part the finding is about (or `null`) |
| `fingerprint` | String, indexed | stable hash for cross-review dedup of dismissed findings |
| `payload` | Mixed | check-specific structured payload (e.g. suggested new row, suggested rating delta) |
| `rationale` | String | LLM-generated explanation |
| `status` | enum `pending\|accepted\|dismissed` | default `"pending"` |
| `statusChangedAt`, `statusChangedBy` | Date, ObjectId(User) | populated by the triage endpoint |

### 5.2 Routes

| # | Method | Path | Purpose |
|---|---|---|---|
| 23 | POST | `/modelling/fmea/review/` | Body `{ fmeaId }`. Start a new review. `requestedBy` from JWT. **Synchronous** — does not return until all 4 checks complete (or the configured timeout fires). `400` on missing `fmeaId`. Returns the persisted review document. |
| 24 | GET | `/modelling/fmea/review/?fmeaId=...` | List reviews for the FMEA, newest first. `400` on missing `fmeaId`. |
| 25 | GET | `/modelling/fmea/review/:id` | Get one review (with all embedded findings). `404` if not found. |
| 26 | PATCH | `/modelling/fmea/review/:reviewId/finding/:findingId` | Body `{ status }` where status ∈ `accepted\|dismissed\|pending`. Updates `statusChangedAt`/`statusChangedBy` from the JWT user. Dismissed-finding fingerprints are remembered across future reviews of the same FMEA. |

### 5.3 What the four checks do

| Check | What it asks the LLM |
|---|---|
| `coverage` | Does every Part / failure-mode combination have a row? Suggest missing rows. |
| `mitigation` | Are S/O/D ratings consistent with the stated controls and recommended actions? Flag suspicious gaps. |
| `evidenceGap` | Does each `actionTaken` claim have a supporting trace to an external evidence element? Flag undefended claims. |
| `causeEffect` | Is each cause→effect chain internally consistent and physically plausible? Flag broken chains. |

Findings carry both a free-text `rationale` and a structured `payload` so the UI can offer one-click "apply" (create the suggested row / patch the suggested rating). See [Phase 8 spec][1] for payload shapes.

[1]: ../../principia_prototype/docs/superpowers/specs/2026-05-30-fmea-ai-critique-design.md

---

## 6. Export (`/modelling/fmea/export`)

XLSX or DOCX export of a single FMEA. **Binary streaming** — does NOT follow the JSON envelope on success.

### 6.1 Route

| # | Method | Path | Purpose |
|---|---|---|---|
| 27 | GET | `/modelling/fmea/export/:id?format=xlsx\|docx` | Stream the export. Default headers: `Content-Type: application/vnd.openxmlformats-officedocument.{spreadsheetml.sheet\|wordprocessingml.document}`, `Content-Disposition: attachment; filename="<sanitised>"`. |

**Errors (still JSON-enveloped):**
- `400` — `format` missing or not in `{xlsx, docx}`
- `404` — FMEA not found
- `413` — `ROW_CAP_EXCEEDED` (FMEA has more rows than the export service's hard cap)
- `500` — other failures

**Security note:** the controller re-sanitises the filename in the `Content-Disposition` header (`[\r\n"\\] → _`) as defence-in-depth against header injection even though the export services already sanitise via `safeFilename`.

### 6.2 What's in the export

Both formats render the same row set (sorted by `rowOrder`):
- All core FMEA cells (item, function, failureMode, ..., S/O/D, RPN, action arc)
- FMECA cells when `analysisKind === "FMECA"` (αm, βm, λp, t, Cm)
- FMEDA cells when `analysisKind === "FMEDA"` (safetyRelated, safetyMechanism, smCoverage, λ_SP)
- A **Traces** column resolved via `fmeaTraceNames.resolveTraceNames(rows)` (one trace query + one batched `TraceabilityService.resolveElements`) → `"Type: Name; Type: Name"` per row.

XLSX uses `exceljs` (pure-Node, ncc-bundle-safe). DOCX uses `docx` (pure-Node). No external converter.

---

## 7. Cross-cutting concerns

### 7.1 FMEA elements participate in the digital thread

`fmearows` is one of the collections probed by `TraceabilityService.resolveElement(s)` — see `TRACEABILITY_API.md` §3. The resolver returns `{ type: "FMEARow", name: "<itemLabel> — <failureMode>" }`.

The `digitalThread/:projectID` report attributes FMEA rows to the **Inspections** V-Model phase (FMEA is the inspections phase deliverable in Principia's V-Model template).

### 7.2 Derived fields cannot be set from outside

Every controller/service path that touches `severity`/`occurrence`/`detection`/`revisedSeverity`/`revisedOccurrence`/`revisedDetection`/`failureModeRatio`/`failureEffectProbability`/`failureRate`/`missionPhaseTime`/`smCoverage` triggers a recompute of `rpn`/`revisedRpn`/`modeCriticality`/`singlePointFailureRate`. The four derived fields are silently stripped from incoming payloads and stamped fresh. **Do not pass them — they will be overwritten.**

### 7.3 Cascade-delete semantics

- Deleting an FMEA model: drops all its rows in `fmearows`, pulls the FMEA `_id` from any Project's `fmeaModels[]`, then deletes the header.
- Deleting an FMEA row: pulls the row `_id` from `FMEAModel.rows`.
- Deleting an FMEA row does **NOT** auto-delete traceability docs that have the row as source/target — call the trace endpoints (`DELETE /traces/:targetId` for outgoing, or generic traceability routes for incoming) explicitly. The row's own outgoing trace doc *is* auto-cleaned when its last target is removed (§3.3).

### 7.4 Cross-cutting ActivityLog mirror (Phase 9d-5)

Every authenticated FMEA write is mirrored into the cross-cutting `ActivityLog` collection (the same one Traceability observers feed). Pattern:

| FMEA action | ActivityLog entry |
|---|---|
| `FMEAModel.create(data, actor)` | `action='model:create'`, `targetType='FMEAModel'`, `targetId=fmea._id`, `targetName=fmea.name`, `model=fmea._id` |
| `FMEAModel.update(id, patch, actor)` | `action='model:update'`, `deltas=[{path,type:'field',before,after}]` per changed field |
| `FMEAModel.delete(id, actor)` | `action='model:delete'` |
| `FMEAModel.transition(id, to, comment, actor)` | `action='model:update'` with `metadata={kind:'transition', fromState, toState, comment}` |
| `FMEAModel.createNewRevision(id, actor)` | TWO entries: `model:create` for new FMEA with `metadata={kind:'fork', previousRevisionId}` + `model:update` for source supersede |
| `FMEARow.create(data, actor)` | `action='element:create'`, `targetType='FMEARow'`, `model=fmeaModel` |
| `FMEARow.update(id, patch, actor)` | `action='element:update'`, `deltas` per changed field. No-op updates produce no entry. |
| `FMEARow.delete(id, actor)` | `action='element:delete'` |
| `FMEARow.bulkUpdate(entries, actor)` | One `element:update` per row whose patch actually changed fields |

Conventions:
- The `model` field on each row event points at the parent FMEA's `_id` so consumers can filter "all activity on this FMEA" with one indexed query.
- `targetName` on row events is `"<itemLabel> — <failureMode>"` (matches the format `TraceabilityService.resolveElements` uses).
- **Logging is best-effort** — wrapped in try/catch in the service. A log-emit failure never breaks the underlying write. Failures are warned to the server console.
- Activity mirroring is **opt-in** via the actor parameter (same pattern as `revisionHistory`). Calls without `actor` produce no log entries (back-compat for tests + seed scripts).

Read API (existing `ActivityLog` endpoints, no FMEA-specific routes):
- `GET /adminapi/activitylog/recent` — global feed; filter by `?action=model:update&targetType=FMEAModel`
- `GET /adminapi/activitylog/byTarget/:id` — "history of this FMEA / row"
- `GET /adminapi/activitylog/byUser/:userId` — "what did Alice do this week"

### 7.5 Identification & display names

When you need a human-readable label for an FMEA row in a cross-model context (e.g. inside a traceability link list), the canonical form is `"<itemLabel> — <failureMode>"` — that's what `TraceabilityService.resolveElement` returns for `fmearows` lookups.

---

## 8. Complete router inventory (27 routes)

| # | Method | Full path |
|---|--------|-----------|
| 1 | POST | `/modelling/fmea/model/` |
| 2 | GET | `/modelling/fmea/model/:id` |
| 3 | GET | `/modelling/fmea/model/:id/bulk` |
| 4 | GET | `/modelling/fmea/model/getbyowner/:userId` |
| 5 | GET | `/modelling/fmea/model/getbycollaborator/:userId` |
| 6 | PUT | `/modelling/fmea/model/:id` |
| 7 | PUT | `/modelling/fmea/model/:id/spreadsheet-snapshot` |
| 8 | PUT | `/modelling/fmea/model/:id/addcollaborator` |
| 9 | DELETE | `/modelling/fmea/model/:id/removecollaborator/:userId` |
| 10 | DELETE | `/modelling/fmea/model/:id` |
| 11 | POST | `/modelling/fmea/row/` |
| 12 | POST | `/modelling/fmea/row/bulk-create` |
| 13 | POST | `/modelling/fmea/row/bulk-update` |
| 14 | PUT | `/modelling/fmea/row/:id` |
| 15 | PUT | `/modelling/fmea/row/:id/order` |
| 16 | DELETE | `/modelling/fmea/row/:id` |
| 17 | GET | `/modelling/fmea/row/:id/traces` |
| 18 | POST | `/modelling/fmea/row/:id/traces` |
| 19 | DELETE | `/modelling/fmea/row/:id/traces/:targetId` |
| 20 | GET | `/modelling/fmea/component-profile/?projectId=...` |
| 21 | POST | `/modelling/fmea/component-profile/upsert-batch` |
| 22 | DELETE | `/modelling/fmea/component-profile/:id` |
| 23 | POST | `/modelling/fmea/review/` |
| 24 | GET | `/modelling/fmea/review/?fmeaId=...` |
| 25 | GET | `/modelling/fmea/review/:id` |
| 26 | PATCH | `/modelling/fmea/review/:reviewId/finding/:findingId` |
| 27 | GET | `/modelling/fmea/export/:id?format=xlsx\|docx` |

---

## 9. Key findings for tool builders

- **Primary "load everything" endpoint:** `GET /modelling/fmea/model/:id/bulk` — header + all rows (sorted) + per-row `traceCount`. Use this for the editor's initial load.
- **List-my-FMEAs requires 2 calls** (mirror of Projects): `getbyowner/:userId` + `getbycollaborator/:userId`, merge by `_id`.
- **No `/list` endpoint** — owner/collaborator scoping is the only listing strategy. Anonymous / cross-user listing is not supported.
- **Derived fields are read-only** — never pass `rpn`, `revisedRpn`, `modeCriticality`, `singlePointFailureRate` in request bodies. They will be stripped and recomputed.
- **`elementId` (UUID) is not the same as `_id`** — `_id` is the API handle, `elementId` is the OMG-style cross-model identity used by traceability and SysML element references.
- **`bulk-create` always regenerates `elementId`s** — client-supplied UUIDs are stripped.
- **Component-profile `projectId` is a query string param**, not a path param (the one outlier in the FMEA API).
- **Review is synchronous** — `POST /review/` blocks until all 4 checks finish. Long-running calls; set client timeouts accordingly (the server has its own LLM-call timeout via `AbortController`).
- **Row-level trace endpoints (`/row/:id/traces*`) are a convenience wrapper** around `/modelling/traceability/*` — they manage the row's own outgoing trace doc only. For incoming traces and arbitrary multi-element links, use the generic traceability routes (see `TRACEABILITY_API.md`).
- **Export is binary** — `Content-Type: application/vnd.openxmlformats-...`, NOT the JSON envelope. Only errors come back as JSON.
