> # ⛔ DEFERRED — NOT IN v1 SCOPE
>
> **The EMF / Ecore APIs (Ecore metamodel CRUD, EMF instance CRUD, and code generation) are intentionally EXCLUDED from the v1 Isaac agent.** The EMF/Ecore backend is **subject to change**, so these endpoints and their tools are **deferred** until it stabilizes. Do **not** implement these as agent tools or in the mock for v1.
>
> This file preserves the read-only audit (2026-06-03) so the work can be re-activated later. When EMF stabilizes, re-verify against the running backend before promoting any of this into `../API_REFERENCE.md` and the contract.
>
> **Deferred tools (20):** create_epackage, list_epackages, get_epackage_structure, create_eclass, list_eclasses, update_eclass, delete_eclass, create_eattribute, list_attributes, delete_eattribute, create_ereference, list_references, delete_ereference, generate_code, check_generated_code, create_instance, list_instances, get_instance, update_instance, delete_instance. (`list_generated_services` was dropped outright — no endpoint.)

# EMF / Ecore REST API (DEFERRED)

All routers mount at `/`, so the path in each router file is the full path. All endpoints sit behind the global JWT middleware. Success envelope `{ ActionType:"OK", data }` (HTTP 200); ⚠️ many Ecore endpoints return **HTTP 200 with `ActionType:"ERROR"`** on failure — inspect `ActionType`, not status. Some handlers have no try/catch and emit an HTML 500.

---

## 1. EPackages

### `create_epackage` → `POST /modelling/ecore/epackage/add`
- **Body:** `name` (string), `namespaceuri` (string), `namespaceprefix` (string), optional graph `x`, `y`, `width`, `height`. ⚠️ REST body keys are `namespaceuri`/`namespaceprefix` (not `nsURI`/`nsPrefix`). No controller validation.
- **Response:** `200` `{ ActionType:"OK", data:<EPackage doc> }`.
- **Child packages:** `POST /modelling/ecore/epackage/addsubpackage/:id` (`:id` = parent EPackage id, same body).

### `list_epackages` → `GET /modelling/ecore/epackage/list`
- No params/body. `200` `{ ActionType:"OK", data:<EPackage[]> }`. Paged: `GET /modelling/ecore/epackage/listwithpagination/:page/:limit`.

### `get_epackage_structure` → compose (no single structure route)
Preferred: `GET /modelling/ecore/epackage/contents/:id` (EPackage with populated classes/enums/attributes/references; 500 on error). Otherwise: `GET /modelling/ecore/epackage/get/:id` + `GET /modelling/ecore/eclass/list/:id`. EMF JSON: `GET /modelling/ecore/epackage/emf/:id`.

---

## 2. EClasses

### `create_eclass` → `POST /modelling/ecore/eclass/create/:id`
- `:id` = parent **EPackage** id (required). Body: `name`, `abstract`, `interface`, optional graph fields. Creates a graph node + pushes id into the package `classes` array.

### `list_eclasses` → `GET /modelling/ecore/eclass/list/:id`
- `:id` = **EPackage** id (⚠️ not an EClass id). Returns `<EClass[]>`.

### `update_eclass` → fan-out setters (preferred) or generic update
Generic `PUT /modelling/ecore/eclass/update/:id` (whole body forwarded; opaque). Predictable setters (each `:id` = EClass id, single-field body, returns updated EClass):

| Field | Route | Body |
|---|---|---|
| name | `PUT /modelling/ecore/eclass/setName/:id` | `{ name }` |
| abstract | `PUT /modelling/ecore/eclass/setAbstract/:id` | `{ abstract }` |
| interface | `PUT /modelling/ecore/eclass/setInterface/:id` | `{ interface }` (aliased `isInterface` internally) |
| super class | `PUT /modelling/ecore/eclass/setSuperClass/:id` | `{ superClassId }` |

Remove super class: `DELETE /modelling/ecore/eclass/removeSuperClass/:id`.

### `delete_eclass` → `DELETE /modelling/ecore/eclass/delete/:id`
- `:id` = EClass id. Cascade-deletes attributes/references. Bulk: `DELETE /modelling/ecore/eclass/deleteMany` body `{ ids: string[] }`.

---

## 3. EAttributes

### `create_eattribute` → `POST /modelling/ecore/eattribute/create/:id`
- `:id` = parent **EClass** id. Body (exact): `name` (def `"Attribute"`), `type` (**datatype name string** — `EString`/`EInt`/`EBoolean`/`EDouble`/`EDate`…; **validated**), `visibility` (def `"public"`), `lowerBound` (def 0), `upperBound` (def 1). ⚠️ body key is `type` (tool param `eType → type`). Other flags (`ordered`/`unique`/`many`/`required`(def **true**)/`changeable`/`volatile`/`transient`/`unsettable`/`derived`) default at create, set later via `set*`.

### `list_attributes` → `GET /modelling/ecore/eattribute/list/:id`
- `:id` = **EClass** id. Returns `<EAttribute[]>`, unpopulated.

### `delete_eattribute` → `DELETE /modelling/ecore/eattribute/delete/:id`
- `:id` = **EAttribute** id.

### Setters (no generic update for attributes)
`setName`, `setType` (re-validated), `setOrdered`/`setUnique`/`setMany`/`setRequired`/`setChangeable`/`setVolatile`/`setTransient`/`setUnsettable`/`setDerived` (bool), `setLowerBound`/`setUpperBound` (number) — all `PUT /modelling/ecore/eattribute/set*/:id`, single-field body, returns `updateOne` result.

---

## 4. EReferences

### `create_ereference` → `POST /modelling/ecore/ereference/create/:id`
- `:id` = parent (source) **EClass** id. Body (exact): `name` (def `"Reference"`), `type` (**ObjectId of TARGET `EClassInstance`** — not a datatype, not validated), `isContainment` (def false — ⚠️ key is `isContainment`), `lowerBound` (0), `upperBound` (1), `ordered`/`unique`/`many` (false), `required` (false — differs from attributes), `changeable` (true). ⚠️ tool params `eReferenceType → type`, `containment → isContainment`.

### `list_references` → `GET /modelling/ecore/ereference/list/:id`
- `:id` = **EClass** id. `type` populated to `{ _id, name }`.

### `delete_ereference` → `DELETE /modelling/ecore/ereference/delete/:id`

### Reference update
- **Generic (preferred):** `PUT /modelling/ecore/ereference/update/:id` — partial multi-field (`name`, `ordered`, `unique`, `lowerBound`, `upperBound`, `many`, `required`, `changeable`, `volatile`, `transient`, `unsettable`, `derived`, `isContainment`, `resolveProxies`; only `!== undefined` applied). ⚠️ `type` cannot change after create.
- **Setters:** attribute family + `setContainment` (key `isContainment`) + `setResolveProxies`.

---

## 5. Code Generation & Instances

### `generate_code` → `POST /codegen/generate/:ePackageId`
- No body (userId from JWT, project access checked). `200` `{ ActionType:"OK", data:{ success, ePackageId, ePackageName, outputDir, generatedFiles, eClasses } }`. ⚠️ Instance routes go live only after a server reload. Backend method is `generateAll`.

### `check_generated_code` → `GET /codegen/status/:ePackageId`
- `200` `{ ActionType:"OK", data:{ ePackageId, isGenerated } }` (boolean at `data.isGenerated`).

### `list_generated_services` → ❌ dropped (no endpoint).

### Instance CRUD — ⚠️ dynamic routes only
Served by per-EClass generated routers under `/api/epackage/:ePackageId/:eClassNameLower`, registered at server startup. Derived pattern:

| Tool | Method + path |
|---|---|
| create_instance | `POST /api/epackage/:ePackageId/:eClassNameLower/` |
| list_instances | `GET /api/epackage/:ePackageId/:eClassNameLower/` (`?query` filters) |
| get_instance | `GET /api/epackage/:ePackageId/:eClassNameLower/:id` |
| update_instance | `PUT /api/epackage/:ePackageId/:eClassNameLower/:id` |
| delete_instance | `DELETE /api/epackage/:ePackageId/:eClassNameLower/:id` |

Caveats: routes don't exist until generation + server restart; path depends on lowercased EClass name; generated `create`/`list` ignore `x`/`y`/`filters`. When re-activated, reach these via a configurable route template (`INSTANCE_ROUTE_TEMPLATE`, default `/api/epackage/{ePackageId}/{eClassName}/{id}`) so a future stable endpoint (`/codegen/instance/:ePackageId/:eClassName[/:id]`) can be swapped in via config.

---

## Appendix — argument-name mapping (deferred EMF tools)

| Tool param | REST body field | Endpoint |
|---|---|---|
| `namespaceuri` / `namespaceprefix` | same | epackage/add |
| `eType` | `type` | eattribute/create |
| `eReferenceType` (target class id) | `type` | ereference/create |
| `containment` | `isContainment` | ereference/create + setContainment |
| `interface` | `interface` (aliased `isInterface`) | eclass/setInterface |
