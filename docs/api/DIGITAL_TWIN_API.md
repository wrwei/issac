> **Provenance:** Audited 2026-06-03 (read-only) from the Principia Node + Java backend source. Reference for building agent tools against the Digital Twin / simulation capability. See `../API_REFERENCE.md`.

# Principia "Digital Twin" Capability — REST API

## 1. What "Digital Twin" maps to

It maps to **two complementary clusters**, both present and wired into the server:

### (A) Primary — the `DigitalTwin` module (3D model + live telemetry)
A first-class domain that bridges a physical-world **3D representation** (glTF/GLB/OBJ) to **SysML v2 system models**, with **live telemetry bindings** that push real-world values onto SysML elements.
- Model `core/models/DigitalTwin/DigitalTwinModel.js` ("Bridges physical-world 3D representations with SysML v2 system models. Analogous to GSNModel and CAEModel.")
- Router `core/routers/digitaltwin/DigitalTwinRouter.js` (mounted `/digital-twin`), controller + service, frontend `digital-twin-editor/`.

### (B) Supporting — Modelica + FMU co-simulation (the "executable twin")
Physics/behaviour via **Modelica** (OpenModelica) and **FMU** (FMI4j) simulation, coupled to SysML via **SimulationBinding**.
- Node: `core/routers/modelica/{ModelicaModelRouter,FMUModelRouter}.js`, `core/routers/simulationbinding/SimulationBindingRouter.js`, bridge `core/services/simulation/OpenModelicaClient.js`.
- Java: `java-services/module-modelica/.../ModelicaController.java` (`@Controller("/modelica")`).

**Primary capability = (A)**; (B) is the simulation engine that makes a twin executable. Both documented below.

### Auth & envelope (all Node endpoints)
`router.use(authMiddleware)` — JWT required; `DEBUG_MODE` bypasses; owner = `req.user._id`. Success `{ "ActionType":"OK", "data":<payload> }`; error `{ "ActionType":"ERROR", "message":<string> }` (500, or 400/404 for validation/not-found).

---

## 2. Node REST endpoints

### 2.1 Digital Twin — `/digital-twin` (`DigitalTwinRouter.js`, 22 routes)

| Method | Full path | Path params | Request body | Response `data` |
|---|---|---|---|---|
| POST | `/digital-twin/` | — | `{ name, description?, collaborators?[] }` (owner from JWT) | created `DigitalTwinModel` |
| GET | `/digital-twin/` | — | — | all twins |
| GET | `/digital-twin/:id` | `id` | — | one twin; 404 if missing |
| PUT | `/digital-twin/:id` | `id` | partial fields (`_id`,`__v`,`owner` stripped) | updated twin |
| DELETE | `/digital-twin/:id` | `id` | — | delete result (rm's `uploads/digital-twin/:id`, pulls from projects) |
| POST | `/digital-twin/:id/upload/model` | `id` | multipart `file` (≤5; `.gltf .glb .obj .mtl`, ≤100MB) | twin + `companionFiles` |
| POST | `/digital-twin/:id/upload/texture` | `id` | multipart `file` (`.png .jpg .jpeg .bmp .tga .hdr .exr .webp`, ≤50MB) | updated twin |
| GET | `/digital-twin/:id/parts` | `id` | — | `partMappings[]` |
| POST | `/digital-twin/:id/parts` | `id` | PartMapping `{ meshName(req), partId?, meshPath?, label?, position?, rotation?, scale?, highlightColor?, visible? }` | updated twin |
| PUT | `/digital-twin/:id/parts/:partId` | `id`,`partId` | partial PartMapping | updated twin |
| DELETE | `/digital-twin/:id/parts/:partId` | `id`,`partId` | — | updated twin |
| GET | `/digital-twin/:id/scene` | `id` | — | `sceneConfig` |
| PUT | `/digital-twin/:id/scene` | `id` | partial SceneConfig (`position, rotation, scale, cameraPosition, cameraTarget, backgroundColor, ambientLightIntensity`) | updated twin |
| GET | `/digital-twin/:id/bindings` | `id` | — | `dataBindings[]` (sysmlElement/sysmlModel populated) |
| POST | `/digital-twin/:id/bindings` | `id` | DataBinding `{ sysmlElement(req), sysmlModel?, dataType(req: number\|string\|boolean), propertyPath?(def 'featureValue'), bindingId?(auto), unit?, label?, history?, parentElementId?, parentElementName?, elementName?, showIn3D? }` | updated twin (server sets `apiEndpoint=/digital-twin/:id/data/:bindingId`) |
| PUT | `/digital-twin/:id/bindings/:bindingId` | `id`,`bindingId` | partial (`bindingId`,`apiEndpoint` immutable) | updated twin |
| DELETE | `/digital-twin/:id/bindings/:bindingId` | `id`,`bindingId` | — | updated twin |
| PUT | `/digital-twin/:id/data` | `id` | `{ values: { <label\|bindingId>: value }, timestamp? }` | `{ timestamp, updated:[...] }` |
| PUT | `/digital-twin/:id/data/:bindingId` | `id`,`bindingId` | `{ value, timestamp? }` | `{ bindingId, value, timestamp, sysmlElement, propertyPath }` |
| GET | `/digital-twin/:id/data/:bindingId` | `id`,`bindingId` | — | `{ bindingId, label, dataType, unit, value, lastUpdated }`; 404 |
| GET | `/digital-twin/:id/data/:bindingId/history` | `id`,`bindingId` | — | current value only (history stubbed) |

**Live-data side effect:** `pushData`/`pushDataBatch` coerce `value` to the binding's `dataType` and write it onto the SysML element via `SElement.updateOne({_id:sysmlElement}, {$set:{[propertyPath]:value}})` — the live model-update mechanism.

### 2.2 Modelica models — `ModelicaModelRouter.js` (mounted `/`, absolute paths)
CRUD: `POST /modelling/modelica/modelicamodel/add` (`{name, description?, collaborators?, source?}`, owner from JWT) · `GET /get/:id` · `/getbyname/:name` · `/list` · `/listwithpagination/:page/:limit` · `POST /search` · `/getbyowner/:userId` · `/getbycollaborator/:userId` · `/getowner/:id` · `/getcollaborators/:id` · `/getsource/:id` · `PUT /setname/:id` · `/setdescription/:id` · `/setsource/:id` `{source}` · `/update/:id` · `/addcollaborator/:id` · `DELETE /delete/:id` · `/deletebyname/:name` · `/deletemany` · `/removecollaborator/:id/:userId`.

Simulation (proxy Java): `GET /modelling/modelica/test-connection` (Java `/health`) · `POST /modelicamodel/validate/:id` · `POST /modelicamodel/simulate/:id` (`{startTime?=0, stopTime?=1, stepSize?=0.01, tolerance?=1e-6, solver?='dassl'}` → compiles+simulates, parses CSV into `data.simulation.parsedData={variables,time[],data{}}`) · `POST /modelicamodel/export-fmu/:id` (returns `downloadUrl`) · `GET /modelicamodel/download-fmu/:id/:modelName` (streams `.fmu`).

### 2.3 FMU models — `FMUModelRouter.js` (mounted `/`)
`FMUModel`: `name(req), description?, owner?, collaborators[], project(req), fmuFileName, fmuFilePath, fmuFileSize, fmiVersion, modelName, guid, generationTool, generationDate, variables[{name,causality,variability,type,start,unit,description}], defaultSimulationParams`.
Routes: `POST /modelling/modelica/fmumodel/add` (`{name, description?, project}`) · `POST /fmumodel/upload` (multipart `.fmu` ≤100MB + `{name?, description?, project, fmuModelId?}`) · `GET /get/:id` · `/getbyname/:name` · `/list` · `/listwithpagination/:page/:limit` · `/getbyproject/:projectId` · `/getbyowner/:userId` · `/getvariables/:id` · `/download/:id` (res.download) · `PUT /setname/:id` · `/setdescription/:id` · `/update/:id` · `/setsimulationparams/:id` `{startTime,stopTime,stepSize,tolerance}` · `/addcollaborator/:id` · `POST /refreshmetadata/:id` · `POST /simulate/:id` (→ Java `/simulate-fmu`) · `DELETE /delete/:id` · `/deletemany` · `/removecollaborator/:id/:userId`.

### 2.4 SimulationBinding — `SimulationBindingRouter.js` (mounted `/`)
`SimulationBinding`: `name(req), description?, project(req), sysmlModelId(req), modelicaModelId?|fmuModelId?, modelicaVariables[], bindings[{sysmlElementId(req), sysmlAttributeName?, modelicaVariableName(req), direction: sysmlToModelica|modelicaToSysml}], lastSyncAt, lastSyncStatus`.
Routes: `POST /simulation-binding/add` · `GET /get/:id` · `/by-project/:projectId` · `/by-sysml-model/:id` · `/by-modelica-model/:id` · `/by-fmu-model/:id` · `PUT /update/:id` · `/:id/bindings` `{bindings:[]}` · `/:id/modelica-variables` `{modelicaVariables:[]}` · `POST /:id/parse-variables` · `POST /:id/sync` (bi-directional → `{modelParameters, updatedSource, updatedAttributes, errors[]}`) · `DELETE /delete/:id`.

---

## 3. Java service endpoints (port 8081) — `@Controller("/modelica")`

Called by Node `OpenModelicaClient` with `getJavaServiceHeaders()`. Shared `SimulationParameters`: `{ startTime=0.0, stopTime=1.0, stepSize=0.01, numberOfIntervals=null, tolerance=1e-6, solver="dassl", modelParameters:{} }`.

| Method | Path | Request | Response (key fields) |
|---|---|---|---|
| POST | `/modelica/compile` | `{ modelicaCode, modelName }` | `{ success, modelName, output, durationMs, executablePath, error }` |
| POST | `/modelica/simulate` | `{ modelName, parameters }` | `{ success, modelName, log, durationMs, resultFilePath, error }` |
| POST | `/modelica/validate` | `{ modelicaCode, modelName }` | `{ valid, modelName, output, error }` |
| POST | `/modelica/export-fmu` | `{ modelicaCode, modelName }` | `{ success, modelName, output, durationMs, fmuFilePath, fmuSize, downloadUrl, error }` |
| POST | `/modelica/simulate-fmu` | `{ fmuFilePath, parameters }` | `{ success, modelName, fmiVersion, description, variableNames[], timeData[], variableData{}, steps, durationMs, error }` (FMI4j, no OpenModelica needed) |
| GET | `/modelica/download-fmu/{modelName}` | path | binary `.fmu` |
| GET | `/modelica/fmu-info?fmuFilePath=...` | query | `{ modelName, fmiVersion, description, guid, generationTool, variables[], variableCount, default* , error }` |
| GET | `/modelica/health` | — | `{ available, version, status }` |
| POST | `/modelica/parse` | `{ modelicaCode }` | `{ success, classes[], variables[], errors[], error }` (regex parser) |
| POST | `/modelica/parse-xtext` | `{ modelicaCode }` | same shape (Xtext AST) |
| POST | `/modelica/sync-parameter` | `{ modelicaCode, parameterValues:{} }` | `{ success, updatedCode, updatedParameters, errors[], error }` |
| DELETE | `/modelica/cleanup/{modelName}` | path | `{ success, message, error }` |

---

## 4. Model-level summary
- **DigitalTwinModel:** `POST /digital-twin/` → `GET /digital-twin/:id|/`. Standalone top-level model (collection `digitaltwinmodels`).
- **ModelicaModel:** `POST /modelling/modelica/modelicamodel/add` → `/get/:id`. Source on the doc; simulation reads `model.source`.
- **FMUModel:** `POST /fmumodel/add` then `POST /fmumodel/upload`; fetch `/get/:id` or `/getbyproject/:projectId`. Requires `project`.
- **SimulationBinding:** `POST /simulation-binding/add` (links one `sysmlModelId` to one `modelicaModelId` OR `fmuModelId`).

Adjacent (Modelica metamodel/AST, not execution): `MElementRouter`, `MStoredDefinitionRouter`, `MClassDefinitionRouter`, `MComponentClauseRouter`, `MExtendsClauseRouter`, `MImportClauseRouter`, `MEquationSectionRouter`, `MAlgorithmSectionRouter`, `MAnnotationRouter`, `MEnumerationLiteralRouter`.
