> **Provenance:** Audited 2026-06-03 (read-only) from the Principia Node backend source. Reference for building agent tools against GSN. NOTE: the v1 Isaac agent reaches GSN only via EOL (`run_eol_gsn`); these REST endpoints are the surface for *future* dedicated GSN tools. See `../API_REFERENCE.md`.

# Principia GSN (Goal Structuring Notation) — REST API Documentation

## 1. Overview & Conventions

### 1.1 Base prefixes
GSN routers are mounted in `server/app.js`. Two prefix families:

| Family | Mount base | Used by |
|---|---|---|
| Element / relationship routers | `/modelling/gsn/<element>` | Goal, Strategy, Solution, Context, Assumption, Justification, Module, ContractModule, SupportedBy, InContextOf, AwayGoal, AwaySolution, AwayContext, ChoiceNode, ModuleReference, ContractModuleReference |
| GSN model router | `/` (self-prefixed `/modelling/gsn/gsnmodel/...`) | GSNModel container |

Element router → base path:

| Router | Mount path |
|---|---|
| goalRouter | `/modelling/gsn/goal` |
| strategyRouter | `/modelling/gsn/strategy` |
| solutionRouter | `/modelling/gsn/solution` |
| contextRouter | `/modelling/gsn/context` |
| assumptionRouter | `/modelling/gsn/assumption` |
| justificationRouter | `/modelling/gsn/justification` |
| moduleRouter | `/modelling/gsn/module` |
| contractModuleRouter | `/modelling/gsn/contract-module` |
| supportedByRouter | `/modelling/gsn/supported-by` |
| inContextOfRouter | `/modelling/gsn/in-context-of` |
| awayGoalRouter | `/modelling/gsn/away-goal` |
| awaySolutionRouter | `/modelling/gsn/away-solution` |
| awayContextRouter | `/modelling/gsn/away-context` |
| choiceNodeRouter | `/modelling/gsn/choice-node` |
| moduleReferenceRouter | `/modelling/gsn/module-reference` |
| contractModuleReferenceRouter | `/modelling/gsn/contract-module-reference` |
| gsnModelRouter | `/` (paths start `/modelling/gsn/gsnmodel/...`) |

### 1.2 Authentication
Global JWT, applied per-router (`router.use(authMiddleware)`). All GSN endpoints (including GET reads) require a Bearer token. Missing → `401 {ActionType:"Error", message:"Token is missing"}`. `DEBUG_MODE=true` bypasses. `req.user._id` is used as `owner` when creating a GSNModel.

### 1.3 Response envelope shapes (two styles)
**(A) Element & relationship controllers** (`res.json`):
```json
// success
{ "code": 200, "message": "<Type> <action> successfully", "data": <object|array>, "ActionType": "OK" }
// not found
{ "code": 404, "message": "<Type> not found" }
// error
{ "code": 500, "message": "Failed to <action> <Type>", "error": "<error.message>" }
```
**(B) GSNModel controller** (`res.send`):
```json
{ "ActionType": "OK", "data": <result> }            // success
{ "ActionType": "ERROR", "message": "<error>" }      // HTTP 500
```
(Note `"ERROR"` here vs `"Error"` from auth vs `"OK"` everywhere.)

### 1.4 The GSN element model
All GSN elements are **Mongoose discriminators on the `SACMElement` base collection** (flattened SACM 2.2). Concrete type in `__t`. The `GSNModel` container is separate.

| Element | `__t` | Role |
|---|---|---|
| Goal | `Goal` | Claim/goal node; adds `isPublic`, `undeveloped`, `toBeSupportedByContract` |
| Strategy | `Strategy` | Reasoning step |
| Solution | `Solution` | Evidence node |
| Context | `Context` | Contextual info |
| Assumption | `Assumption` | Assumed claim |
| Justification | `Justification` | Justifying claim |
| Module | `Module` | Container; `argumentationElement[]` |
| ContractModule | `ContractModule` | Binds modules; `participantPackage[2..*]` |
| SupportedBy | `SupportedBy` | **Relationship edge**; `source[1..*]`, `target[1..*]` |
| InContextOf | `InContextOf` | **Relationship edge**; `source[1..*]`, `target[1..*]` |
| AwayGoal/AwaySolution/AwayContext | resp. | Cross-module references |
| ChoiceNode | `ChoiceNode` | Choice point; adds `choice` (String) |
| ModuleReference / ContractModuleReference | resp. | References a Module/ContractModule; field `module` |

Only `SupportedBy` and `InContextOf` are relationship/edge types; everything else is a node.

### 1.5 Common element fields (flattened SACM)
`_id`, `__t`, `gid` (auto-UUID), `name` (ObjectId→LangString — **accepts a plain string on create/update**, auto-creates the LangString), `description` (ObjectId→Description — same string convenience), `content` (MultiLangString), `implementationConstraint[]`, `note[]`, `taggedValue[]`, `uninstantiated` (bool, default false), plus base flags.

### 1.6 Name/description string convenience
On create/update, a string `name`/`description` is transparently converted to the nested SACM `LangString`/`Description→MultiLangString→ExpressionLangString` chain. On update, existing nested docs are mutated in place. `gid` auto-generated; `_id`/`__v`/`__t` stripped from update bodies.

### 1.7 Container-linking create params (all element types)
- `moduleId` — adds the new element's `_id` to that Module's `argumentationElement[]`.
- `gsnModelId` — adds it to that GSNModel's `modelElements[]` (for query scoping / Epsilon).
On delete, the element is auto-removed from its parent Module and GSNModel; nested SACM objects + graph nodes/edges cascade-deleted.

---

## 2. Per-node-type endpoints

All element routers share the identical CRUD shape:

| Method | Path | Controller | Body | Success |
|---|---|---|---|---|
| POST | `<base>/` | `create` | element fields + optional `moduleId`, `gsnModelId` | `{code:200, data, ActionType:"OK"}` |
| GET | `<base>/` | `getAll` | — | `{code:200, data:[...], ActionType:"OK"}` |
| GET | `<base>/:id` | `getById` | — | doc or 404 |
| PUT | `<base>/:id` | `update` | partial fields | doc or 404 |
| DELETE | `<base>/:id` | `delete` | — | `{data:<deleted doc>}` or 404 |

`getById` populates `name`, `description` (deep through `content.value`), `content`, and (Goal) `metaClaim`. Type-specific body fields:

- **Goal** (`/modelling/gsn/goal`): `isPublic` (def false), `undeveloped` (def false), `toBeSupportedByContract` (def false), `assertionDeclaration` (enum, def `'asserted'`), `metaClaim` (ObjectId[]).
- **Strategy / Solution / Context**: common fields only.
- **Assumption / Justification**: `assertionDeclaration`, `metaClaim`.
- **Module** (`/modelling/gsn/module`): `argumentationElement` (ObjectId[]). **Extra route:** `GET /modelling/gsn/module/:id/elements` → deeply-populated contained elements (404 if module missing).
- **ContractModule** (`/modelling/gsn/contract-module`): `argumentationElement[]`, `participantPackage[]` (min 2).
- **AwayGoal/AwaySolution/AwayContext**: away references (AwayGoal has `assertionDeclaration`, `metaClaim`).
- **ChoiceNode** (`/modelling/gsn/choice-node`): `choice` (String, def null).
- **ModuleReference / ContractModuleReference**: `module` (ObjectId → Module/ContractModule), `referencedArtifactElement[]`.

Example create:
```json
POST /modelling/gsn/goal
{ "name": "System is acceptably safe", "description": "Top goal", "isPublic": true, "moduleId": "<moduleId>", "gsnModelId": "<gsnModelId>" }
```

---

## 3. Relationship endpoints (SupportedBy, InContextOf)

Connections are **first-class element documents**, not sub-routes. Create one (with `source`/`target` arrays) to connect; delete it to disconnect.

### 3.1 SupportedBy — `/modelling/gsn/supported-by`
Body: `source` (ObjectId[], **min 1, required**), `target` (ObjectId[], **min 1, required**), `isCounter` (def false), `isMany` (def false), `isOptional` (def false), `isChoice` (def false), `reasoning` (ObjectId, def null), `requies` (Number, def 0 — **sic, schema typo for "requires"**), `assertionDeclaration` (def `'asserted'`), plus `name`/`description` (string ok) and `moduleId`/`gsnModelId`.
```json
POST /modelling/gsn/supported-by
{ "source": ["<goalId>"], "target": ["<solutionId>"], "moduleId": "<moduleId>", "gsnModelId": "<gsnModelId>" }
```
Standard CRUD. `getById` populates `source`/`target`/`reasoning`/`name`/`description`/`content`. **Delete** removes the relationship doc + cascades (parent unlink, nested SACM, graph edges) — does NOT delete source/target nodes.

### 3.2 InContextOf — `/modelling/gsn/in-context-of`
Identical structure (AssertedContext): same `source`/`target` (min 1), `isCounter`, `isMany`, `isOptional`, `isChoice`, `reasoning`, `requies`, `assertionDeclaration`. Same CRUD + cascade.

> No `/connect` or `/disconnect` sub-routes — create the relationship document to connect, delete it to disconnect.

---

## 4. Model-level routes (GSNModel)

GSNModel fields: `name` (req), `description`, `owner` (req → User), `collaborators[]`, `modelElements[]`, `graphNodes[]`, `graphEdges[]`. All routes absolute (router mounted at `/`), auth required, envelope style (B).

**Create:** `POST /modelling/gsn/gsnmodel/add` — body `{ name, description, collaborators?, createDefaultModule?, moduleName?, moduleDescription? }`. `owner` taken from `req.user._id` (NOT body). If `createDefaultModule:true` + `moduleName`, a default Module is created and its id returned as `data.defaultModuleId`.

**Read:** `GET /modelling/gsn/gsnmodel/get/:id` (owner/collaborators populated) · `/getbyname/:name` · `/list` · `/listwithpagination/:page/:limit` (`{data,total,page,limit,totalPages}`) · `POST /search` (body = Mongo query) · `/getbyowner/:userId` · `/getbycollaborator/:userId` · `/getowner/:id` · `/getcollaborators/:id` · `/getmodelelements/:id`.

**Update (PUT):** `/setname/:id` `{name}` · `/setdescription/:id` `{description}` · `/update/:id` (arbitrary; `_id/__v/__t` stripped) · `/addcollaborator/:id` `{userId}` · `/addmodelelement/:id` `{elementId}` · `/addmodelelements/:id` `{elementIds:[]}` · `/addgraphnode/:id` `{nodeId}` · `/addgraphedge/:id` `{edgeId}`.

**Export:** `GET /modelling/gsn/gsnmodel/export/:id` → self-contained JSON `{ exportVersion, exportedAt, gsnModel:{name,description}, modules:[{type:"Module",_id,name,description,elements:[...],relationships:[...]}] }` (`__t`→`type`, ObjectIds stringified, name/description deeply populated; only SupportedBy/InContextOf → `relationships`).

**Delete:** `DELETE /delete/:id` (cascade through each element's service `.delete()`, then SACM sweep, then the model) · `/deletebyname/:name` (no cascade) · `/deletemany` `{ids:[]}` (no cascade) · `/removecollaborator/:id/:userId` · `/removemodelelement/:id/:elementId` (unlink only) · `/removemodelelements/:id` `{elementIds:[]}` (unlink only).

### 4.1 `?elementId` deep-link focus
**Not a backend parameter** — it is a frontend route query consumed by `GSNEditorPage.vue`: after the diagram loads, `lf.focusOn({id})` + `lf.selectElementById(id)` pan/zoom to the element whose LogicFlow node id equals the GSN element's `_id`. Used for deep-link navigation (e.g. from traceability). Sibling query params: `projectId`, `moduleId`, `rootModuleId`, `phaseName`. No server endpoint participates.

---

## 5. Complete router inventory (18 files; `index.js` is a barrel, not mounted)

The 16 element/relationship routers each expose `POST /`, `GET /`, `GET /:id`, `PUT /:id`, `DELETE /:id` (Module adds `GET /:id/elements` before `/:id`). `gsnModelRouter.js` exposes the ~26 absolute `/modelling/gsn/gsnmodel/...` paths in §4.

### Key findings / caveats
- **Two envelope styles coexist** (element vs GSNModel); auth failures use `ActionType:"Error"`. Handle all casings.
- **Connections are documents, not sub-routes**; `source`/`target` are arrays with min-length-1 validators.
- **`name`/`description` accept plain strings** on create/update.
- **`moduleId` + `gsnModelId`** attach a new element to its module and model.
- **GSNModel create ignores body `owner`** — always uses `req.user._id`.
- **Schema typo: `requies`** (not `requires`).
