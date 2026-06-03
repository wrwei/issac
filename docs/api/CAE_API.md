> **Provenance:** Audited 2026-06-03 (read-only) from the Principia Node backend source. Reference for building agent tools against CAE. See `../API_REFERENCE.md` for the v1 tool contract.

# CAE (Claims-Arguments-Evidence) Subsystem — REST API Documentation

## 1. Overview & Conventions

CAE **is fully exposed over HTTP** (NOT services-only or EOL-only). 10 routers, 10 controllers, 11 services, mounted in `server/app.js`.

### Mounting & base prefixes
| Router | Mounted at | Base path |
|---|---|---|
| `CAEClaimRouter.js` | `/modelling/cae/claim` | `/modelling/cae/claim` |
| `ArgumentRouter.js` | `/modelling/cae/argument` | `/modelling/cae/argument` |
| `EvidenceRouter.js` | `/modelling/cae/evidence` | `/modelling/cae/evidence` |
| `SupportsRouter.js` | `/modelling/cae/supports` | `/modelling/cae/supports` |
| `IsSubClaimOfRouter.js` | `/modelling/cae/issubclaimof` | `/modelling/cae/issubclaimof` |
| `IsEvidenceForRouter.js` | `/modelling/cae/isevidencefor` | `/modelling/cae/isevidencefor` |
| `CAEModuleRouter.js` | `/modelling/cae/module` | `/modelling/cae/module` |
| `CAEModuleInterfaceRouter.js` | `/modelling/cae/moduleinterface` | `/modelling/cae/moduleinterface` |
| `CAEModuleBindingRouter.js` | `/modelling/cae/modulebinding` | `/modelling/cae/modulebinding` |
| `caeModelRouter.js` | `/` (root) | `/modelling/cae/caemodel/...` (declared inline) |

### Authentication
Every router applies `authMiddleware`. Bearer JWT required; missing → 401. `req.user` attached on success; `DEBUG_MODE=true` bypasses. Only `CAEModel.create` reads `req.user._id` (as `owner`).

### Response envelopes (two styles)
**(A) element/relationship/module** (`res.json`): `{code:200, message, data, ActionType:"OK"}` success; `{code:404, message}` not found (**no `ActionType` on 404/500**); `{code:500, message, error}`.
**(B) CAEModel** (`res.send`): `{ActionType:"OK", data}` success; `{ActionType:"ERROR", message}` always HTTP 500 (no 404 path).

### CAE element model
Discriminators on the shared `SACMElement` base (collection `sacmelements`), keyed by `__t`:

| `__t` | SACM base | Role |
|---|---|---|
| `CAEClaim` | Claim | Claim/assertion node |
| `Argument` | ArgumentReasoning | Reasoning structure (field `structure`) |
| `Evidence` | ArtifactReference | Evidence reference (field `referencedArtifactElement[]`) |
| `Supports` | AssertedInference | source(s) support target(s) |
| `IsEvidenceFor` | AssertedEvidence | evidence → claim |
| `IsSubClaimOf` | AssertedInference | sub-claim → parent claim |
| `CAEModule` | ArgumentPackage | container of `argumentationElement[]` |
| `CAEModuleInterface` | ArgumentPackageInterface | `implements` (1 package, **required**) |
| `CAEModuleBinding` | ArgumentPackageBinding | `participantPackage[≥2]` |

**`CAEModel`** is a separate top-level collection (not a discriminator), like GSNModel: `modelElements`, `graphNodes`, `graphEdges`, `owner`, `collaborators`.

### Common create/update conventions
- `name` plain string → auto-creates nested `LangString`; `description` plain string → `Description→MultiLangString→ExpressionLangString`. `gid` auto-UUID.
- Optional placement fields stripped before persist: `moduleId` (`$addToSet` into a CAEModule/CAEModuleInterface `argumentationElement`), `caeModelId` (into `CAEModel.modelElements`).
- Update: string name/description update nested docs in place; `_id`/`__v`/`__t` stripped.
- Delete: cascade — remove from parent module + CAEModel, delete nested SACM objects, delete graph nodes/edges. Returns pre-deletion doc (or null → 404).

---

## 2. Per-element endpoints

All element routers share: `POST /`, `GET /`, `GET /:id`, `PUT /:id`, `DELETE /:id`.

- **CAEClaim** (`/modelling/cae/claim`): body `name`, `description`, `content`, `assertionDeclaration` (def `'asserted'`), `metaClaim[]`, `uninstantiated` (def false), base flags, `moduleId`, `caeModelId`. `GET /:id` populates `name`/`description`/`content`/`metaClaim`.
- **Argument** (`/modelling/cae/argument`): distinct field `structure` (ObjectId → ArgumentPackage). No `assertionDeclaration`/`metaClaim`.
- **Evidence** (`/modelling/cae/evidence`): distinct field `referencedArtifactElement` (ObjectId[]).

---

## 3. Relationship endpoints (Supports, IsEvidenceFor, IsSubClaimOf)

NOT add/remove sub-routes — each is a **first-class discriminator element with full CRUD**; the link is expressed via `source`/`target` arrays. Bases: `/modelling/cae/supports`, `/modelling/cae/isevidencefor`, `/modelling/cae/issubclaimof`. Routes: `POST /`, `GET /`, `GET /:id`, `PUT /:id`, `DELETE /:id`.

Shared body (AssertedRelationship): `source` (ObjectId[], **req, min 1**), `target` (ObjectId[], **req, min 1**), `isCounter` (def false, req), `reasoning` (ObjectId, optional), `requies` (Number, def 0 — **schema typo for "requires"**), `assertionDeclaration` (def `'asserted'`), `metaClaim[]`, plus common `name`/`description`/`content`/`gid` and `moduleId`/`caeModelId`.

Semantics: `Supports` = asset(s) support target(s); `IsSubClaimOf` = sub-claim→parent; `IsEvidenceFor` = evidence→claim. **Create** with `{source:[...],target:[...]}`; empty arrays → 500 validator error. **Remove** = `DELETE /:id` (cascade). `GET /:id` populates `source`/`target`/`reasoning`/`name`/`description`/`content`.

---

## 4. Module endpoints

- **CAEModule** (`/modelling/cae/module`): CRUD + `GET /:id/elements` (deeply-populated `argumentationElement`; `[]` if none, 404 if module missing). Body: `name`, `description`, `content`, `uninstantiated`, `argumentationElement[]`, + helpers. (Children are normally attached by passing `moduleId` when creating *them*.)
- **CAEModuleInterface** (`/modelling/cae/moduleinterface`): CRUD; **required** field `implements` (ObjectId → ArgumentPackage); `argumentationElement[]`.
- **CAEModuleBinding** (`/modelling/cae/modulebinding`): CRUD; field `participantPackage` (ObjectId[], **validator requires ≥2**); `argumentationElement[]`.

---

## 5. Model-level routes (CAEModel) — `caeModelRouter`, mounted at `/`, envelope style (B)

**Create:** `POST /modelling/cae/caemodel/add` — body `{ name, description?, collaborators?, createDefaultModule?, moduleName?, moduleDescription? }`. `owner` from `req.user._id`. Returns CAEModel + `defaultModuleId`.

**Read:** `GET /modelling/cae/caemodel/get/:id` · `/getbyname/:name` · `/list` · `/listwithpagination/:page/:limit` (`{data,total,page,limit,totalPages}`) · `POST /search` (raw query) · `/getbyowner/:userId` · `/getbycollaborator/:userId` · `/getowner/:id` · `/getcollaborators/:id` · `/getmodelelements/:id`.

**Update (PUT):** `/setname/:id` · `/setdescription/:id` · `/update/:id` (`_id/__v/__t` stripped) · `/addcollaborator/:id` `{userId}` · `/addmodelelement/:id` `{elementId}` · `/addmodelelements/:id` `{elementIds:[]}` · `/addgraphnode/:id` `{nodeId}` · `/addgraphedge/:id` `{edgeId}`.

**Delete:** `DELETE /delete/:id` (cascade by `__t` through each CAE service) · `/deletebyname/:name` · `/deletemany` `{ids:[]}` (no cascade) · `/removecollaborator/:id/:userId` · `/removemodelelement/:id/:elementId` (unlink only) · `/removemodelelements/:id` `{elementIds:[]}` (unlink only).

---

## 6. Complete router inventory

Nine routers share `POST /`, `GET /`, `GET /:id`, `PUT /:id`, `DELETE /:id` (CAEModule adds `GET /:id/elements`): `CAEClaimRouter`, `ArgumentRouter`, `EvidenceRouter`, `SupportsRouter`, `IsSubClaimOfRouter`, `IsEvidenceForRouter`, `CAEModuleRouter`, `CAEModuleInterfaceRouter`, `CAEModuleBindingRouter`. Plus `caeModelRouter` (25 absolute `/modelling/cae/caemodel/...` paths — §5). Supporting: `CAEServiceHelper.js` (nested-SACM + cascade). Models in `core/models/cae/`.

### Key findings / gotchas
- **Relationships are full CRUD elements, not add/remove sub-routes**; deletion is the "remove".
- **Two envelope styles** (element 404 omits `ActionType`; CAEModel reports all errors as 500).
- **CAEModel `owner` comes from the JWT**, not the body.
- **Schema typo `requies`**; `CAEModuleInterface.implements` required; `CAEModuleBinding.participantPackage` ≥2; relationship `source`/`target` ≥1 — violations are 500s.
- CAEModel `delete/:id` cascades; `deletemany`/`removemodelelement(s)` do not.
