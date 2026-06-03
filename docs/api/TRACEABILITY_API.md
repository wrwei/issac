> **Provenance:** Audited 2026-06-03 (read-only) from the Principia Node backend source. Reference for building agent tools against Traceability. See `../API_REFERENCE.md`.

# Traceability Subsystem — REST API Documentation

## 1. Overview & Conventions

### Base prefix
All endpoints live under **`/modelling/traceability/`**. (The router is mounted at `/` in `app.js`; every route string inside `TraceabilityRouter.js` begins with `/modelling/traceability/...`, so the strings below are the full callable paths.)

### Authentication (global JWT)
Global JWT middleware (`app.js`) runs before all routers. Every request needs `Authorization: Bearer <token>`; missing/invalid → `401 { errCode:"-1", errorInfo:"Token is missing" }`. No traceability route is public. `DEBUG_MODE=true` bypasses (injects a debug user).

### Response envelope
Success (200): `{ "ActionType":"OK", "data":<payload> }`. Error: `{ "ActionType":"ERROR", "message":"<msg>" }` — `400` for `add`/`addObserver` validation and `getByID` missing/`"undefined"` id; `500` for other catch blocks. Auth layer may also return `401`.

### What a traceability link IS (`TraceabilityModel`)
A **cross-model, one-source-to-many-targets** relationship doc in collection `traceabilities` (`{timestamps:true}`):

| Field | Type | Required | Notes |
|---|---|---|---|
| `name` | String | No | Optional label |
| `description` | String | No | Optional |
| `source` | ObjectId | **Yes** | Generic ref to ANY entity (no `ref`) — the single source element |
| `targets` | [ObjectId] | **Yes** | Target entity IDs (generic, any collection); ≥1 at creation |
| `observers` | [ObserverSchema] | No | Embedded digital-thread watchers |
| `projectID` | ObjectId | **Yes** | `ref:"Project"` |

Indexes: `{projectID}`, `{source}`, `{'observers.targetId'}`. Embedded `ObserverSchema` (`_id:false`): `name` (unique within link; auto `<elementType>.<propertyPath>`), `targetId` (ObjectId), `propertyPath` (String), `propertyType` (`"field"`|`"relationship"`), `lastKnownValue` (Mixed), `snapshotAt` (Date).

On **create**, the link `_id` is pushed into the project's `traceability_models`; on **delete**, pulled out.

---

## 2. All endpoints

### Create
- **`POST /modelling/traceability/add`** — body `{ name?, description?, source, targets, projectID }`. `source` req (else 400), `targets` non-empty array req (else 400), `projectID` req (else 400). Side effect: push into `Project.traceability_models`. `data` = created doc.

### Read
- **`GET /get/:id`** — one link. Missing/`"undefined"` id → 400; not found → 500.
- **`GET /getByProject/:projectID`** — `find({projectID})` → array.
- **`GET /getBySource/:source`** — `find({source})` → array.
- **`GET /getByTarget/:targetID`** — `find({targets:targetID})` → array.
- **`GET /getByEntity/:entityID`** — `{ asSource:[...], asTarget:[...] }`.
- **`GET /digitalThread/:projectID`** — V-Model digital-thread report. `data`: `{ totalLinks, crossPhaseLinks, coveredPhases, totalPhases, phaseCoverage:{<phase>:{tracedElements,totalElements,asSource,asTarget}}, matrix:{<srcPhase>:{<tgtPhase>:count}}, links:[{ id, name, sourceId, targetIds[], sourcePhase, targetPhases[], targetPhaseMap, sourceName, sourceType, sourceModel, targetNames[], targetTypes[], targetModels[], updatedAt }] }`. Phases (fixed V-Model order): `requirements_analysis, system_design, subsystem_design, module_design, implementation, inspections, integration, readiness, acceptance`. Builds `elementId→phase` by traversing `Project.phases[].models[]` → `ModelModel` → underlying `sysmlmodels`/`gsnmodels` (`modelElements[]`), `digitaltwinmodels` (`partMappings[].partId`), `modelicamodels`/`fmumodels` (model `_id` is the element).

### Update
- **`PUT /update/:id`** — body subset `{ name?, description?, source?, targets? }` (`projectID` not updatable). `data` = `updateOne` result.
- **`PUT /setName/:id`** `{name}` · **`PUT /setDescription/:id`** `{description}` — `updateOne` result.
- **`PUT /addTarget/:id`** `{targetID}` — `$addToSet`.
- **`DELETE /removeTarget/:id`** `{targetID}` — `$pull`. (Method is DELETE but carries a body and only edits `targets` — does not delete the link.)

### Observer / Digital-Thread (staleness watching)
- **`GET /observers/element/:elementId`** — links with an observer watching the element. `data`: `[{ traceabilityId, name, observers:[<matching>] }]`. (Declared before `:id` routes.)
- **`POST /:id/observers`** — body `{ targetId, propertyPath, propertyType, name? }` (first three req; `propertyType` ∈ `field|relationship`; dup name → 400). Snapshots current value as `lastKnownValue`/`snapshotAt`, `$push`. `data` = the observer.
- **`GET /:id/observers`** — list observers.
- **`GET /:id/observers/check`** — staleness check per observer (delta scan via `ActivityLogService` + live value compare; deleted element → `elementDeleted:true`). `data`: `[{ name, targetId, propertyPath, propertyType, lastKnownValue, snapshotAt, stale, currentValue, deltaCount, deltas?, elementDeleted? }]`.
- **`PUT /:id/observers/refresh`** — re-snapshot ALL observers. `data`: per-observer `{name,lastKnownValue,snapshotAt}` or `{name,error}`.
- **`PUT /:id/observers/:observerName/refresh`** — re-snapshot one (500 if link/observer missing or element deleted).
- **`DELETE /:id/observers/:observerName`** — `$pull` one. `updateOne` result.

### Element resolution
- **`POST /resolveElements`** — body `{ ids: string[] }` → `data`: `[{ id, type, name }]` (DigitalTwinPart entries add `digitalTwinName`). Probes base collections in parallel: `selements` (SysML; name from `packageName`/`declaredName`), `sacmelements` (GSN/CAE; name via LangString refs), `eclasses`, `eclassinstances`, `modelicamodels`, `fmumodels`, `digitaltwinmodels` (+ `partMappings`→`DigitalTwinPart`), `fmearows` (name = `itemLabel — failureMode`). Handles field-level decryption when enabled.

### Delete
- **`DELETE /delete/:id`** — pulls `id` from `Project.traceability_models`, then `deleteOne`. 500 if not found.
- **`DELETE /deleteByProject/:projectID`** — `deleteMany({projectID})` (no project-array cleanup).
- **`DELETE /deleteByEntity/:entityID`** — `{ deletedAsSource, deletedAsTarget }`.

---

## 3. Cross-model semantics

Links are **model-type-agnostic**: `source`/`targets` are bare `ObjectId`s with **no `ref` and no type tag** — they may point at any domain collection. There is no stored "link type"; the link is an untyped association distinguished only by optional `name`/`description`.

Element type is **inferred by ObjectId lookup across collections at read time**:
- `resolveElement(id)` probes `selements` (type from `__t`, default `SElement`), `sacmelements` (`__t`, default `SACMElement`), `eclasses`, `eclassinstances`, `modelicamodels`, `fmearows`.
- `resolveElements(ids)` (batch) additionally covers `fmumodels` and `digitaltwinmodels` (+ `partMappings[].partId` → `DigitalTwinPart`).

Only the MongoDB `_id` is persisted per element; names/types are derived dynamically (SysML: `declaredName`/`packageName`; GSN/CAE: `name`→LangString→`content`; Ecore: plain `name`; Modelica/FMU/DT: plain `name`, model `_id` is the traced element; FMEA: `itemLabel` + `failureMode`). When encryption is enabled, raw-driver queries manually `decrypt()` name fields.

The **digital thread** layer adds the V-Model phase dimension: maps each element to a phase (via `Project.phases[].models[]` → `ModelModel` → underlying model elements) and classifies links as intra-/cross-phase to build the phase matrix + coverage stats.

---

## 4. Complete router inventory (23 routes)

| # | Method | Full path |
|---|--------|-----------|
| 1 | POST | `/modelling/traceability/add` |
| 2 | GET | `/modelling/traceability/get/:id` |
| 3 | GET | `/modelling/traceability/getByProject/:projectID` |
| 4 | GET | `/modelling/traceability/getBySource/:source` |
| 5 | GET | `/modelling/traceability/getByTarget/:targetID` |
| 6 | GET | `/modelling/traceability/getByEntity/:entityID` |
| 7 | GET | `/modelling/traceability/digitalThread/:projectID` |
| 8 | PUT | `/modelling/traceability/update/:id` |
| 9 | PUT | `/modelling/traceability/setName/:id` |
| 10 | PUT | `/modelling/traceability/setDescription/:id` |
| 11 | PUT | `/modelling/traceability/addTarget/:id` |
| 12 | DELETE | `/modelling/traceability/removeTarget/:id` |
| 13 | GET | `/modelling/traceability/observers/element/:elementId` |
| 14 | POST | `/modelling/traceability/:id/observers` |
| 15 | GET | `/modelling/traceability/:id/observers` |
| 16 | GET | `/modelling/traceability/:id/observers/check` |
| 17 | PUT | `/modelling/traceability/:id/observers/refresh` |
| 18 | PUT | `/modelling/traceability/:id/observers/:observerName/refresh` |
| 19 | DELETE | `/modelling/traceability/:id/observers/:observerName` |
| 20 | POST | `/modelling/traceability/resolveElements` |
| 21 | DELETE | `/modelling/traceability/delete/:id` |
| 22 | DELETE | `/modelling/traceability/deleteByProject/:projectID` |
| 23 | DELETE | `/modelling/traceability/deleteByEntity/:entityID` |

Route-ordering note: the static `observers/element/:elementId` (#13) is registered before the parameterised `:id/observers...` routes so `observers` is not captured as `:id`.

### Key findings for tool builders
- **`source`/`targets` are untyped ObjectIds** — type is resolved at read time; `resolveElements` is the batch id→`{type,name}` helper.
- **`removeTarget` is a DELETE with a body** that only edits the `targets` array (not a link delete).
- **`update` returns the Mongoose `updateOne` result**, not the document.
- **`digitalThread/:projectID`** is the rich cross-phase coverage report; **`resolveElements`** is the cross-collection naming helper an agent needs to render links.
