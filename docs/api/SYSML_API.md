> **Provenance:** Audited 2026-06-03 (read-only) from the Principia Node backend source. Reference for building agent tools against SysML v2. NOTE: the v1 Isaac agent reaches SysML only via EOL (`run_eol_sysml`); these REST endpoints are the surface for *future* dedicated SysML tools. See `../API_REFERENCE.md` for the v1 tool contract.

# Principia SysML v2 REST API Reference

Audience: engineers building agent tools against the SysML v2 subsystem of the Principia Node.js/Express backend (port 3000). This document is pattern-focused: it describes the shared route shapes and cross-cutting conventions in full, then provides a complete router inventory so any of the 180+ element endpoints can be reconstructed without per-type duplication.

Source of truth: `principia_prototype/server/core/routers/sysmlv2/*.js` (182 router files), mounted in `principia_prototype/server/app.js`, backed by controllers in `core/controllers/sysmlv2/` and config-driven services in `core/services/sysmlv2/`.

---

## 1. Overview & Conventions

### 1.1 Base prefix and mounting
All SysML v2 element routers are mounted under the prefix:

```
/modelling/sysmlv2/<element-kebab-segment>
```

The kebab segment is declared per-router in `app.js` (e.g. `SPartDefinitionRouter` → `/modelling/sysmlv2/spart-definition`). Mount segments are lowercase kebab-case and do not map 1:1 to the discriminator name — see the catalogue in §6 for the exact segment of every router.

Three routers do NOT follow the per-element prefix:
- `SysMLModelRouter` — mounted at `/` with absolute paths baked into the router (`/modelling/sysmlv2/sysmlmodel/...`).
- `StandardLibraryRouter` — mounted at `/` with absolute paths (`/modelling/sysmlv2/standard-library/...`).
- `SDocumentationRouter` — mounted at `/modelling`, internal paths begin `/sysmlv2/sdocumentation/...` (so the full prefix is `/modelling/sysmlv2/sdocumentation`).

### 1.2 Authentication (global JWT)
Every router applies `authMiddleware` via `router.use(authMiddleware)`. Auth is JWT bearer-token based on all routes. `DEBUG_MODE=true` bypasses auth (dev only). There are no public SysML v2 routes.

### 1.3 Response envelope
Controllers return a uniform JSON envelope (see `SPackageController.js`):

```jsonc
// Success (HTTP 200)
{ "code": 200, "message": "SPackage created successfully", "data": <result object | array>, "ActionType": "OK" }
// Not found (HTTP 404)
{ "code": 404, "message": "SPackage not found" }
// Error (HTTP 500)
{ "code": 500, "message": "Failed to ...", "error": "<error.message>" }
// Bad request (HTTP 400) — e.g. missing required body field
{ "code": 400, "message": "newParentId is required" }
```

Tool-builder notes:
- `ActionType: "OK"` is present on success but omitted on error responses — treat `ActionType==="OK"` (or `code===200`) as the success signal.
- The payload is always nested under `data`. Lists return `data` as an array.

### 1.4 Config-driven router/service pattern
Most element routers are thin: they wire Express paths to controller methods. The intelligence lives in the services, driven by two central registries:
- `ELEMENT_TYPE_CONFIG` (~77 entries, in `SPackageService.js`) — maps discriminator names to `modelPath`, `servicePath`, `nodeType`, etc.
- `FEATURE_TYPE_CONFIG` (~40 entries, in `definitionUsageHelpers.js`) — maps Usage discriminator names to their service and `ownedArrayField`.

These let generic endpoints (`/features/:typeName`, `/definitions/:typeName`, `/elements/:typeName`) operate across all supported types. The `:typeName` path param is the PascalCase discriminator name (e.g. `SAttributeUsage`, `SPartUsage`) — NOT the kebab mount segment.

### 1.5 SElement discriminator model
All SysML v2 element documents live in a single MongoDB collection using Mongoose discriminators on the `SElement` base schema. The concrete type is stored in `__t` (e.g. `"SRequirementDefinition"`). An element's `_id` is unique across all types; `single/:id` lookups work regardless of type.

### 1.6 Path-ordering caveat
Within each router, specific paths are declared before generic `/:id` / `/:sysmlModelId` paths to avoid Express route collisions. This matters only when reading source; the resolved paths below are unambiguous.

---

## 2. The Common CRUD Route Shape (representative: SPackage, SPartDefinition, SPartUsage)

Nearly every element router exposes this core block. Paths are relative to the router's mount prefix (e.g. prepend `/modelling/sysmlv2/spart-definition`).

| Method | Path | Purpose | Path params | Body |
|---|---|---|---|---|
| POST | `/:sysmlModelId` | Create an element inside the given model | `sysmlModelId` | element fields (e.g. `{ declaredName, ... }`) |
| GET | `/:sysmlModelId` | List all elements of this type in the model | `sysmlModelId` | — |
| GET | `/single/:id` | Get one element by its `_id` | `id` | — |
| PUT | `/:id` | Update element (generic field patch) | `id` | partial fields |
| DELETE | `/:id` | Delete element (cascades owned relationships) | `id` | — |

A few routers vary the delete path (e.g. `SBindingConnectorRouter`: `DELETE /:sysmlModelId/:id`).

### 2.1 Attribute / property update routes
Scalar attributes are updated through dedicated single-purpose PUT routes rather than generic `PUT /:id`, because some fields are derived (§3.2). Body is typically `{ <field>: <value> }`. Representative:
- `PUT /:id/declaredName` — set declared name (drives derived `name`).
- `PUT /:id/declaredShortName` — set declared short name (drives `shortName`).
- `PUT /:id/isAbstract`, `/:id/isVariation`, `/:id/isSufficient`, `/:id/isIndividual` — boolean flags.
- `PUT /:id/direction`, `/:id/portionKind`, `/:id/multiplicity` — Usage-specific.
- Type-specific: `SRequirementUsage` adds `PUT /:id/reqId`; `STransitionUsage` adds `/:id/triggername`, `/:id/source`, `/:id/target`; `SFeatureValue` adds `/:id/value`, `/:id/isinitial`, `/:id/isdefault`.

### 2.2 Documentation routes
- `GET /:id/documentation` — fetch the element's SDocumentation.
- `PUT /:id/documentation` — set/replace body text (drives derived `text` on Requirement types).

### 2.3 Collaborative editing routes
- `GET /:id/editingusers`, `PUT /:id/editingusers` (add), `DELETE /:id/editingusers` (remove).

---

## 3. Key Cross-Cutting Patterns

### 3.1 Definition ↔ Usage edge add/remove
A Usage references its Definition through an edge-creating route, NOT a direct field update. Creates an `SFeatureTyping` relationship + graph edge; removal only unlinks (never deletes the Definition).

```
POST   /modelling/sysmlv2/<x>-usage/:id/<x>-definition     body: { <x>DefinitionId, sysmlModelId }
DELETE /modelling/sysmlv2/<x>-usage/:id/<x>-definition     body: { <x>DefinitionId }
```
Confirmed: `spart-usage/:id/part-definition`, `srequirement-usage/:id/requirement-definition`, `sinterface-usage/:id/interface-definition` (Item/Attribute/Port usages follow the same `<x>-definition` shape). A more general variant exists: `POST|DELETE /modelling/sysmlv2/spart-usage/:id/feature-typing` (types against any `Type`).

### 3.2 Derived properties (do NOT set directly)
- `name` ← `declaredName` (via `effectiveName()`) → `PUT /:id/declaredName`.
- `shortName` ← `declaredShortName` → `PUT /:id/declaredShortName`.
- `text` ← `SDocumentation.body` (Requirement Def/Usage only) → documentation routes (§2.2).
- Owned-feature collections (`nestedPort`, `ownedItem`, `ownedAttribute`) ← FeatureMembership → feature routes (§3.3).

### 3.3 FeatureMembership: owned features
Features inside a definition/usage are created through their parent (a FeatureMembership is auto-created). Generic config-driven routes:
```
POST   /:id/features/:typeName                  # create new usage + documentation + FeatureMembership
PUT    /:id/features/:typeName/link             # link an existing usage
PUT    /:id/features/:typeName/:usageId/unlink  # unlink (keep the usage doc)
DELETE /:id/features/:typeName/:usageId         # remove (and cascade)
GET    /:id/features/:typeName                  # list owned features
```
`:typeName` is the PascalCase discriminator (e.g. `SAttributeUsage`). `POST` commonly takes `?sysmlModelId=...` plus a body of the new usage's fields. Parallel pattern for owned Definitions via `SOwningMembership`: `POST /:id/definitions/:typeName`, `DELETE /:id/definitions/:typeName/:elementId`, etc. Package level: `POST /modelling/sysmlv2/spackage/:id/elements/:typeName`.

Some routers expose convenience aliases (`POST /:id/attribute-usage`, `POST /:id/port-usage`) alongside the generic routes.

### 3.4 Composite names
Composite display names `"UsageName : DefinitionName"` are NOT returned by the backend; the frontend computes them. The backend returns raw usages with populated definition name via `GET /:id/attribute-usages`, `GET /:id/port-usages` (on `SPartDefinitionRouter`). Agent tools must join usage + definition name themselves.

### 3.5 Specialization / subclassification / subsetting / redefinition
- Definitions: `POST|DELETE /:id/subclassification`.
- Usages: `POST|DELETE /:id/subsetting`, `/:id/redefinition`, `/:id/reference-subsetting`.
- FeatureMembership edges: `POST|DELETE /:id/feature-part` (Part), `/:id/feature-item` (Item/State/Enum/Interface), `/:id/feature-attribute`, `/:id/feature-port`, `/:id/feature-requirement`.

### 3.6 Atomic reparent
`PUT /modelling/sysmlv2/reparent/:elementId` — Body `{ newParentId }`. Moves an element's OwningMembership/FeatureMembership to a new parent without delete+create. Returns `{ data:{ element, newParentId }, ActionType:"OK" }`, or `{ message:"Element is already in the target parent" }`.

### 3.7 Generic catch-all router
Mounted last: `app.use('/modelling/sysmlv2/:anyType', SElementGenericRouter)`. Matches only when `:id` is a 24-hex ObjectId. Backstops two ops for any type: `POST /:anyType/:id/features/:typeName` and `PUT /:anyType/:id/:propertyName`.

---

## 4. Relationship & Membership route shape

Relationship routers (`SFeatureTyping`, `SSpecialization`, `SSubclassification`, `SSubsetting`, `SRedefinition`, `SConjugation`, `SAnnotation`, `SDependency`, `SImport`, …) share the CRUD block (§2) plus:
```
PUT /:id/isImplied
POST|DELETE /:id/ownedRelationship , /:id/source , /:id/target , /:id/relatedElement
# endpoint-specific (FeatureTyping): PUT /:id/typedFeature ; GET /byTypedFeature/:featureId ; GET /byType/:typeId
# (Specialization): PUT /:id/general , /:id/specific ; GET /byGeneral/:generalId , /bySpecific/:specificId
```
Membership routers (`SOwningMembership`, `SFeatureMembership`, ~17 specialized) share CRUD plus `PUT /:id/membername`, `/:id/membershortname`, `/:id/visibility`; `GET /namespace/:namespaceId`, `/owningtype/:typeId`, `/ownedmemberelement/:elementId`, `/ownedmemberfeature/:featureId`.

---

## 5. Model-level routes (SysMLModelRouter)

Mounted at `/` with absolute paths. A `SysMLModel` owns `modelElements`, collaborators, and metamodels.

Create/Read:
- `POST /modelling/sysmlv2/sysmlmodel/add`
- `GET /modelling/sysmlv2/sysmlmodel/get/:id` · `/getbyname/:name` · `/list` · `/listwithpagination/:page/:limit`
- `POST /modelling/sysmlv2/sysmlmodel/search`
- `GET .../getbyowner/:userId` · `/getbycollaborator/:userId` · `/getowner/:id` · `/getcollaborators/:id` · `/getmetamodels/:id` · `/getmodelelements/:id`
- `GET /modelling/sysmlv2/sysmlmodel/bulk/:id` — **primary "load everything" endpoint** (full model graph).

Export/Import:
- `GET .../export/:id` (feeds Java `POST /sysmlv2/generate`) · `GET .../exportomg/:id` (OMG JSON) · `POST .../importomg`.

Update: `PUT .../setname/:id`, `/setdescription/:id`, `/update/:id`, `/addcollaborator/:id`, `/addmetamodel/:id`, `/addmodelelement/:id`, `/addmodelelements/:id`.
Delete: `DELETE .../delete/:id`, `/deletebyname/:name`, `/deletemany`, `/removecollaborator/:id/:userId`, `/removemetamodel/:id/:metamodelId`, `/removemodelelement/:id/:elementId`, `/removemodelelements/:id`.

### 5.1 Standard Library (StandardLibraryRouter)
- `GET /modelling/sysmlv2/standard-library/packages` · `/packages/:name` · `/packages/:name/elements`
- `/datatypes` · `/datatypes/:name` (`?library=`) · `/classifiers` · `/classifiers/:name` · `/features` · `/features/:name`
- `GET .../search?q=&library=`
- `POST .../resolve` (body `{ names:[...] }` → name→`_id`) · `POST .../resolve-ids` (`{ ids:[...] }` → `_id`→qualified name)
- Admin: `GET .../status`, `POST .../install`, `POST .../clean`, `GET .../verify`, `GET .../export/:packageName`, `GET .../catalog`.

### 5.2 SDocumentation (mounted at /modelling)
- `POST /modelling/sysmlv2/sdocumentation/create/:sysmlModelId` · `GET /:id` · `PUT /:id` · `DELETE /:id` · `GET /list/:sysmlModelId` · `PUT /:id/body` (source of derived `text`) · `GET /element/:elementId`.

### 5.3 Constraint evaluation
- `GET /modelling/sysmlv2/constraints/:sysmlModelId` — evaluate/validate constraints for a model.

---

## 6. Complete Router Inventory (182 files)

All element routers expose the standard CRUD block (§2) under their mount prefix unless noted. Generic `/features/:typeName`, `/definitions/:typeName`, `editingusers`, attribute-PUT, and documentation routes recur per §2–3.

### Containers & top-level
| Router | Mount prefix | Notes |
|---|---|---|
| `SysMLModelRouter` | `/` (abs `/modelling/sysmlv2/sysmlmodel/*`) | Model lifecycle — §5 |
| `SPackageRouter` | `/modelling/sysmlv2/spackage` | `GET /search/by-name`; add/remove of definitions & usages; `/:id/elements/:typeName`; namespace/membership-import add/remove |
| `SLibraryPackageRouter` | `/modelling/sysmlv2/slibrary-package` | `+isStandard`; `/:id/elements/:typeName` |
| `StandardLibraryRouter` | `/` (abs) | §5.1 |
| `SDocumentationRouter` | `/modelling` (abs) | §5.2 |
| `ConstraintEvaluationRouter` | `/modelling/sysmlv2/constraints` | `GET /:sysmlModelId` |
| `ReparentRouter` | `/modelling/sysmlv2/reparent` | `PUT /:elementId` — §3.6 |
| `SElementGenericRouter` | `/modelling/sysmlv2/:anyType` (catch-all) | §3.7 |

### Definitions & Usages (mount = `/modelling/sysmlv2/<segment>`)
| Concept | Definition (segment) | Usage (segment) |
|---|---|---|
| Part | `spart-definition` | `spart-usage` |
| Attribute | `sattribute-definition` | `sattribute-usage` |
| Item | `sitem-definition` | `sitem-usage` |
| Port | `sport-definition` | `sport-usage` |
| Enumeration | `senumeration-definition` | `senumeration-usage` |
| Requirement | `srequirement-definition` | `srequirement-usage` |
| State | `sstate-definition` | `sstate-usage` |
| Transition | `stransition-definition` | `stransition-usage` |
| Interface | `sinterface-definition` | `sinterface-usage` |
| Connection | `sconnection-definition` | `sconnection-usage` |
| Allocation | `sallocation-definition` | `sallocation-usage` |
| Flow | `sflow-definition` | `sflow-usage` |
| Action | `saction-definition` | `saction-usage` |
| Occurrence | `soccurrence-definition` | `soccurrence-usage` |
| Constraint | `sconstraint-definition` | `sconstraint-usage` |
| Calculation | `scalculation-definition` | `scalculation-usage` |
| Case | `scase-definition` | `scase-usage` |
| Analysis Case | `sanalysis-case-definition` | `sanalysis-case-usage` |
| Use Case | `suse-case-definition` | `suse-case-usage` |
| Verification Case | `sverification-case-definition` | `sverification-case-usage` |
| Concern | `sconcern-definition` | `sconcern-usage` |
| View | `sview-definition` | `sview-usage` |
| Viewpoint | `sviewpoint-definition` | `sviewpoint-usage` |
| Rendering | `srendering-definition` | `srendering-usage` |
| Metadata | `smetadata-definition` | `smetadata-usage` |

Definition-only: `sconjugated-port-definition`. Usage-only: `sreference-usage`, `sexhibit-state-usage`, `sevent-occurrence-usage`, `sinclude-use-case-usage`, `ssatisfy-requirement-usage`, `sassert-constraint-usage`.

### Action / control-flow usages
`saccept-action-usage`, `sassignment-action-usage`, `sfor-loop-action-usage`, `sif-action-usage`, `sloop-action-usage`, `sperform-action-usage`, `ssend-action-usage`, `sterminate-action-usage`, `swhile-loop-action-usage`. Control nodes: `scontrol-node`, `sdecision-node`, `sfork-node`, `sjoin-node`, `smerge-node`.

### Connectors & successions
`sconnector`, `sconnector-as-usage`, `sbinding-connector` (`DELETE /:sysmlModelId/:id`), `sbinding-connector-as-usage`, `ssuccession`, `ssuccession-as-usage`, `sflow`, `ssuccession-flow`, `ssuccession-flow-usage`, `sflow-end`.

### Classifiers / kernel types (KerML-level)
`sclassifier`, `sclass`, `sbehavior`, `sfunction`, `spredicate`, `sstructure`, `sstep`, `sdatatype`, `sfeature`, `sassociation`, `sassociation-structure`, `sinteraction`, `smetaclass`, `smetadata-feature`, `smultiplicity`, `smultiplicity-range`, `spayload-feature`.

### Expressions
`sexpression`, `sboolean-expression`, `sinvariant`, `sinstantiation-expression`, `sconstructor-expression`, `sinvocation-expression`, `strigger-invocation-expression`, `soperator-expression`, `scollect-expression`, `sselect-expression`, `sindex-expression`, `sfeature-chain-expression`, `sfeature-reference-expression`, `smetadata-access-expression`, `snull-expression`. Literals: `sliteral-expression`, `sliteral-boolean`, `sliteral-integer`, `sliteral-rational`, `sliteral-string`, `sliteral-infinity`.

### Relationships (CRUD + source/target/relatedElement/ownedRelationship + isImplied — §4)
`sspecialization`, `ssubclassification`, `ssubsetting`, `sreference-subsetting`, `sredefinition`, `scross-subsetting`, `sfeaturetyping`, `sconjugation`, `sport-conjugation`, `sconjugated-port-typing`, `sfeature-chaining`, `sfeature-inverting`, `stype-featuring`, `sdisjoining`, `sdifferencing`, `sintersecting`, `sunioning`, `sfeaturevalue`, `sannotation`, `sdependency`.

### Memberships (CRUD + membername/membershortname/visibility/namespace finders — §4)
`smembership`, `sowning-membership`, `sfeature-membership`, `sparameter-membership`, `sreturn-parameter-membership`, `sresult-expression-membership`, `sendfeature-membership`, `sobjective-membership`, `ssubject-membership`, `sactor-membership`, `sstakeholder-membership`, `svariant-membership`, `selement-filter-membership`, `sview-rendering-membership`, `srequirement-constraint-membership`, `srequirement-verification-membership`, `sframed-concern-membership`, `sstate-subaction-membership`, `stransitionfeaturemembership`.

### Imports / exposes
`simport`, `smembership-import`, `snamespace-import`, `sexpose`, `smembership-expose`, `snamespace-expose`.

### Annotating elements
`sannotating-element`, `scomment`, `stextual-representation`.

### Enumeration "kind" lookup routers
`sfeature-direction-kind`, `sportion-kind`, `srequirement-constraint-kind`, `sstate-subaction-kind`, `stransition-feature-kind`, `strigger-kind`, `svisibility-kind`.

---

## 7. Key Findings for Tool Builders
- **Success contract:** check `code===200` / `ActionType==="OK"`; payload in `data`. No top-level `success` boolean.
- **`:typeName` is PascalCase discriminator**, the URL mount segment is kebab-case — different namespaces (mount `spart-usage`, typeName `SPartUsage`).
- **Never PUT derived fields** — use `declaredName`/`declaredShortName`/documentation-body/feature routes.
- **Two ways coexist:** type-specific convenience routes (`POST /:id/attribute-usage`) and generic config-driven routes (`POST /:id/features/SAttributeUsage`); the generic routes are forward-looking and backstopped by `SElementGenericRouter`.
- **Load a whole model:** `GET /modelling/sysmlv2/sysmlmodel/bulk/:id`. **Round-trip text/OMG JSON:** `export/:id`, `exportomg/:id`, `importomg`.
