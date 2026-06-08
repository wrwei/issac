"""Mock Principia backend.

Implements the v1 outbound contract (~43 endpoints) with deterministic
canned responses so the agent can be built and tested without MongoDB,
Java, or the real Node backend.
"""

from copy import deepcopy
from fastapi import FastAPI, Query, Body, Path
from fastapi.responses import Response
from mock_principia.fixtures.data import (
    PROJECTS,
    FMEA_MODELS,
    FMEA_ROWS,
    COMPONENT_PROFILES,
    REVIEWS,
    TRACEABILITY_LINKS,
)

app = FastAPI(title="Mock Principia Backend")

# In-memory copies so tests can mutate without affecting fixtures
_projects: list[dict] = []
_fmeas: list[dict] = []
_rows: list[dict] = []
_profiles: list[dict] = []
_reviews: list[dict] = []
_traces: list[dict] = []


def _reset():
    """Reset all stores to fixture data (called before each test)."""
    _projects.clear()
    _projects.extend(deepcopy(PROJECTS))
    _fmeas.clear()
    _fmeas.extend(deepcopy(FMEA_MODELS))
    _rows.clear()
    _rows.extend(deepcopy(FMEA_ROWS))
    _profiles.clear()
    _profiles.extend(deepcopy(COMPONENT_PROFILES))
    _reviews.clear()
    _reviews.extend(deepcopy(REVIEWS))
    _traces.clear()
    _traces.extend(deepcopy(TRACEABILITY_LINKS))


_reset()


@app.get("/health")
async def health():
    return {"status": "ok", "service": "mock-principia"}


@app.post("/reset")
async def reset():
    _reset()
    return {"status": "reset"}


# ═══════════════════════════════════════════════════════════════════════
# Projects
# ═══════════════════════════════════════════════════════════════════════

@app.post("/user/project/add/{userId}")
async def create_project(userId: str, body: dict = Body(...)):
    project = {
        "_id": f"proj-{len(_projects)+1:03d}",
        "name": body.get("name", "Unnamed"),
        "description": body.get("description", ""),
        "owner": userId,
        "collaborators": [],
        "phases": [],
        "createdAt": "2026-06-07T00:00:00.000Z",
        "updatedAt": "2026-06-07T00:00:00.000Z",
    }
    _projects.append(project)
    return {"ActionType": "OK", "data": project}


@app.get("/user/project/getByOwner/{userId}")
async def get_projects_by_owner(userId: str):
    owned = [p for p in _projects if p.get("owner") == userId or (isinstance(p.get("owner"), dict) and p["owner"].get("_id") == userId)]
    return {"ActionType": "OK", "data": owned}


@app.get("/user/project/getByCollaborator/{userId}")
async def get_projects_by_collaborator(userId: str):
    collab = [p for p in _projects if userId in p.get("collaborators", [])]
    return {"ActionType": "OK", "data": collab}


@app.get("/user/project/get/{projectId}")
async def get_project(projectId: str):
    for p in _projects:
        if p["_id"] == projectId:
            return {"ActionType": "OK", "data": p}
    return {"ActionType": "OK", "data": None}


@app.get("/user/project/getByName/{name}")
async def get_project_by_name(name: str):
    for p in _projects:
        if p.get("name") == name:
            return {"ActionType": "OK", "data": p}
    return {"ActionType": "OK", "data": None}


# ═══════════════════════════════════════════════════════════════════════
# FMEA Model
# ═══════════════════════════════════════════════════════════════════════

@app.post("/modelling/fmea/model/")
async def create_fmea(body: dict = Body(...)):
    fmea = {
        "_id": f"fmea-{len(_fmeas)+1:03d}",
        "elementId": f"elem-fmea-{len(_fmeas)+1:03d}",
        "name": body.get("name", "Untitled FMEA"),
        "description": body.get("description", ""),
        "owner": "user-001",
        "analysisKind": body.get("analysisKind", "FMEA"),
        "ratingScheme": body.get("ratingScheme", {"min": 1, "max": 10}),
        "rows": [],
        "createdAt": "2026-06-07T00:00:00.000Z",
    }
    _fmeas.append(fmea)
    return {"ActionType": "OK", "data": fmea}


@app.get("/modelling/fmea/model/{fmeaId}")
async def get_fmea(fmeaId: str):
    for f in _fmeas:
        if f["_id"] == fmeaId:
            return {"ActionType": "OK", "data": f}
    return {"ActionType": "ERROR", "message": "FMEA not found"}


@app.get("/modelling/fmea/model/{fmeaId}/bulk")
async def get_fmea_bulk(fmeaId: str):
    for f in _fmeas:
        if f["_id"] == fmeaId:
            rows = [r for r in _rows if r.get("fmeaModel") == fmeaId]
            rows_sorted = sorted(rows, key=lambda r: r.get("rowOrder", 0))
            for r in rows_sorted:
                r.setdefault("traceCount", 0)
            result = {**f, "rows": rows_sorted}
            return {"ActionType": "OK", "data": result}
    return {"ActionType": "ERROR", "message": "FMEA not found"}


@app.get("/modelling/fmea/model/getbyowner/{userId}")
async def get_fmeas_by_owner(userId: str):
    owned = [f for f in _fmeas if f.get("owner") == userId or (isinstance(f.get("owner"), dict) and f["owner"].get("_id") == userId)]
    return {"ActionType": "OK", "data": owned}


@app.get("/modelling/fmea/model/getbycollaborator/{userId}")
async def get_fmeas_by_collaborator(userId: str):
    collab = [f for f in _fmeas if userId in f.get("collaborators", [])]
    return {"ActionType": "OK", "data": collab}


@app.put("/modelling/fmea/model/{fmeaId}")
async def update_fmea(fmeaId: str, body: dict = Body(...)):
    for f in _fmeas:
        if f["_id"] == fmeaId:
            patch = body.get("patch", body)
            for k in ("name", "description", "analysisKind", "subjectElement", "linkedSysmlModel", "ratingScheme"):
                if k in patch:
                    f[k] = patch[k]
            return {"ActionType": "OK", "data": f}
    return {"ActionType": "ERROR", "message": "FMEA not found"}


@app.put("/modelling/fmea/model/{fmeaId}/addcollaborator")
async def add_fmea_collaborator(fmeaId: str, body: dict = Body(...)):
    for f in _fmeas:
        if f["_id"] == fmeaId:
            uid = body.get("userId", "")
            if uid and uid not in f.get("collaborators", []):
                f.setdefault("collaborators", []).append(uid)
            return {"ActionType": "OK", "data": f}
    return {"ActionType": "ERROR", "message": "FMEA not found"}


@app.delete("/modelling/fmea/model/{fmeaId}/removecollaborator/{userId}")
async def remove_fmea_collaborator(fmeaId: str, userId: str):
    for f in _fmeas:
        if f["_id"] == fmeaId:
            f["collaborators"] = [c for c in f.get("collaborators", []) if c != userId]
            return {"ActionType": "OK", "data": f}
    return {"ActionType": "ERROR", "message": "FMEA not found"}


@app.delete("/modelling/fmea/model/{fmeaId}")
async def delete_fmea(fmeaId: str):
    global _rows
    _rows = [r for r in _rows if r.get("fmeaModel") != fmeaId]
    _fmeas[:] = [f for f in _fmeas if f["_id"] != fmeaId]
    return {"ActionType": "OK", "data": None}


# ═══════════════════════════════════════════════════════════════════════
# FMEA Rows
# ═══════════════════════════════════════════════════════════════════════

@app.post("/modelling/fmea/row/")
async def create_fmea_row(body: dict = Body(...)):
    row = {
        "_id": f"row-{len(_rows)+1:03d}",
        "elementId": f"elem-row-{len(_rows)+1:03d}",
        "fmeaModel": body.get("fmeaModel", ""),
        "rowOrder": body.get("rowOrder", len(_rows) + 1),
        "itemLabel": body.get("itemLabel", ""),
        "function": body.get("function", ""),
        "failureMode": body.get("failureMode", ""),
        "cause": body.get("cause", ""),
        "severity": body.get("severity"),
        "occurrence": body.get("occurrence"),
        "detection": body.get("detection"),
        "rpn": (body.get("severity") or 0) * (body.get("occurrence") or 0) * (body.get("detection") or 0),
        "traceCount": 0,
    }
    _rows.append(row)
    # Add row id to parent FMEA
    for f in _fmeas:
        if f["_id"] == row["fmeaModel"]:
            f.setdefault("rows", []).append(row["_id"])
    return {"ActionType": "OK", "data": row}


@app.post("/modelling/fmea/row/bulk-create")
async def bulk_create_fmea_rows(body: dict = Body(...)):
    fmea_model = body.get("fmeaModel", "")
    rows_input = body.get("rows", [])
    created = []
    for i, r in enumerate(rows_input):
        row = {
            "_id": f"row-bulk-{len(_rows)+1:03d}",
            "elementId": f"elem-row-bulk-{len(_rows)+1:03d}",
            "fmeaModel": fmea_model,
            "rowOrder": r.get("rowOrder", i + 1),
            "itemLabel": r.get("itemLabel", ""),
            "failureMode": r.get("failureMode", ""),
            "severity": r.get("severity"),
            "occurrence": r.get("occurrence"),
            "detection": r.get("detection"),
            "rpn": (r.get("severity") or 0) * (r.get("occurrence") or 0) * (r.get("detection") or 0),
            "traceCount": 0,
        }
        _rows.append(row)
        created.append(row)
    for f in _fmeas:
        if f["_id"] == fmea_model:
            f.setdefault("rows", []).extend(r["_id"] for r in created)
    return {"ActionType": "OK", "data": created}


@app.post("/modelling/fmea/row/bulk-update")
async def bulk_update_fmea_rows(body: dict = Body(...)):
    entries = body.get("entries", [])
    updated = []
    for entry in entries:
        for r in _rows:
            if r["_id"] == entry.get("id"):
                fields = entry.get("fields", {})
                for k, v in fields.items():
                    if k not in ("_id", "elementId", "fmeaModel", "rpn", "revisedRpn", "modeCriticality", "singlePointFailureRate"):
                        r[k] = v
                updated.append(r)
                break
    return {"ActionType": "OK", "data": updated}


@app.put("/modelling/fmea/row/{rowId}")
async def update_fmea_row(rowId: str, body: dict = Body(...)):
    for r in _rows:
        if r["_id"] == rowId:
            fields = body.get("fields", body)
            for k, v in fields.items():
                if k not in ("_id", "elementId", "fmeaModel", "rpn", "revisedRpn", "modeCriticality", "singlePointFailureRate"):
                    r[k] = v
            return {"ActionType": "OK", "data": r}
    return {"ActionType": "ERROR", "message": "Row not found"}


@app.put("/modelling/fmea/row/{rowId}/order")
async def set_fmea_row_order(rowId: str, body: dict = Body(...)):
    for r in _rows:
        if r["_id"] == rowId:
            r["rowOrder"] = body.get("newOrder", r["rowOrder"])
            return {"ActionType": "OK", "data": r}
    return {"ActionType": "ERROR", "message": "Row not found"}


@app.delete("/modelling/fmea/row/{rowId}")
async def delete_fmea_row(rowId: str):
    global _rows
    _rows[:] = [r for r in _rows if r["_id"] != rowId]
    return {"ActionType": "OK", "data": None}


@app.get("/modelling/fmea/row/{rowId}/traces")
async def get_fmea_row_traces(rowId: str):
    traces = []
    for t in _traces:
        if t["source"] == rowId or rowId in t.get("targets", []):
            direction = "outgoing" if t["source"] == rowId else "incoming"
            traces.append({"traceId": t["_id"], "direction": direction, "element": {"id": t["_id"], "type": "Trace", "name": t.get("name", "")}})
    return {"ActionType": "OK", "data": traces}


@app.post("/modelling/fmea/row/{rowId}/traces")
async def add_fmea_row_trace(rowId: str, body: dict = Body(...)):
    return {"ActionType": "OK", "data": {"traceId": f"trace-{len(_traces)+1:03d}", "source": rowId, "targetId": body.get("targetId", "")}}


@app.delete("/modelling/fmea/row/{rowId}/traces/{targetId}")
async def remove_fmea_row_trace(rowId: str, targetId: str):
    return {"ActionType": "OK", "data": None}


# ═══════════════════════════════════════════════════════════════════════
# FMEA Component Profile
# ═══════════════════════════════════════════════════════════════════════

@app.get("/modelling/fmea/component-profile/")
async def list_component_profiles(projectId: str = Query(...)):
    matches = [p for p in _profiles if p.get("project") == projectId]
    return {"ActionType": "OK", "data": matches}


@app.post("/modelling/fmea/component-profile/upsert-batch")
async def upsert_component_profiles(body: dict = Body(...)):
    entries = body.get("entries", [])
    for entry in entries:
        for p in _profiles:
            if p.get("partDefinition") == entry.get("partDefinition") and p.get("project") == body.get("projectId"):
                p.update(entry)
                break
        else:
            _profiles.append({
                "_id": f"cp-{len(_profiles)+1:03d}",
                "project": body.get("projectId"),
                "partDefinition": entry.get("partDefinition"),
                "fit": entry.get("fit"),
                "failureModes": entry.get("failureModes", []),
            })
    return {"ActionType": "OK", "data": _profiles}


@app.delete("/modelling/fmea/component-profile/{profileId}")
async def delete_component_profile(profileId: str):
    global _profiles
    _profiles[:] = [p for p in _profiles if p["_id"] != profileId]
    return {"ActionType": "OK", "data": None}


# ═══════════════════════════════════════════════════════════════════════
# FMEA Review
# ═══════════════════════════════════════════════════════════════════════

@app.post("/modelling/fmea/review/")
async def start_fmea_review(body: dict = Body(...)):
    review = {
        "_id": f"review-{len(_reviews)+1:03d}",
        "fmeaModel": body.get("fmeaId", ""),
        "requestedBy": "user-001",
        "startedAt": "2026-06-07T00:00:00.000Z",
        "finishedAt": "2026-06-07T00:00:05.000Z",
        "status": "complete",
        "modelVersion": "claude-opus-4-7",
        "findings": [
            {
                "_id": f"finding-{len(_reviews)+1:03d}-1",
                "check": "coverage",
                "targetRow": None,
                "fingerprint": "fp-mock-001",
                "rationale": "Mock review finding — coverage gap detected",
                "status": "pending",
            },
        ],
    }
    _reviews.append(review)
    return {"ActionType": "OK", "data": review}


@app.get("/modelling/fmea/review/")
async def list_fmea_reviews(fmeaId: str = Query(...)):
    matches = [r for r in _reviews if r.get("fmeaModel") == fmeaId]
    return {"ActionType": "OK", "data": sorted(matches, key=lambda r: r.get("startedAt", ""), reverse=True)}


@app.get("/modelling/fmea/review/{reviewId}")
async def get_fmea_review(reviewId: str):
    for r in _reviews:
        if r["_id"] == reviewId:
            return {"ActionType": "OK", "data": r}
    return {"ActionType": "ERROR", "message": "Review not found"}


@app.patch("/modelling/fmea/review/{reviewId}/finding/{findingId}")
async def set_fmea_finding_status(reviewId: str, findingId: str, body: dict = Body(...)):
    for r in _reviews:
        if r["_id"] == reviewId:
            for f in r.get("findings", []):
                if f["_id"] == findingId:
                    f["status"] = body.get("status", f["status"])
                    return {"ActionType": "OK", "data": f}
    return {"ActionType": "ERROR", "message": "Finding not found"}


# ═══════════════════════════════════════════════════════════════════════
# FMEA Export
# ═══════════════════════════════════════════════════════════════════════

@app.get("/modelling/fmea/export/{fmeaId}")
async def export_fmea(fmeaId: str, format: str = Query(...)):
    if format not in ("xlsx", "docx"):
        return {"ActionType": "ERROR", "message": "Invalid format"}
    # Return a tiny binary blob
    content = b"PK\x03\x04"  # minimal ZIP/XLSX header
    return Response(
        content=content,
        media_type=f"application/vnd.openxmlformats-officedocument.{'spreadsheetml.sheet' if format == 'xlsx' else 'wordprocessingml.document'}",
        headers={"Content-Disposition": f'attachment; filename="fmea.{format}"'},
    )


# ═══════════════════════════════════════════════════════════════════════
# Traceability
# ═══════════════════════════════════════════════════════════════════════

@app.post("/modelling/traceability/add")
async def add_trace(body: dict = Body(...)):
    trace = {
        "_id": f"trace-{len(_traces)+1:03d}",
        "name": body.get("name", ""),
        "description": body.get("description", ""),
        "source": body.get("source", ""),
        "targets": body.get("targets", []),
        "projectID": body.get("projectID", ""),
    }
    _traces.append(trace)
    return {"ActionType": "OK", "data": trace}


@app.get("/modelling/traceability/get/{traceId}")
async def get_trace(traceId: str):
    for t in _traces:
        if t["_id"] == traceId:
            return {"ActionType": "OK", "data": t}
    return {"ActionType": "ERROR", "message": "Trace not found"}


@app.get("/modelling/traceability/getByProject/{projectID}")
async def list_traces_by_project(projectID: str):
    matches = [t for t in _traces if t.get("projectID") == projectID]
    return {"ActionType": "OK", "data": matches}


@app.get("/modelling/traceability/getBySource/{source}")
async def list_traces_by_source(source: str):
    matches = [t for t in _traces if t.get("source") == source]
    return {"ActionType": "OK", "data": matches}


@app.get("/modelling/traceability/getByTarget/{targetID}")
async def list_traces_by_target(targetID: str):
    matches = [t for t in _traces if targetID in t.get("targets", [])]
    return {"ActionType": "OK", "data": matches}


@app.get("/modelling/traceability/getByEntity/{entityID}")
async def list_traces_by_entity(entityID: str):
    as_source = [t for t in _traces if t.get("source") == entityID]
    as_target = [t for t in _traces if entityID in t.get("targets", [])]
    return {"ActionType": "OK", "data": {"asSource": as_source, "asTarget": as_target}}


@app.get("/modelling/traceability/digitalThread/{projectID}")
async def get_digital_thread(projectID: str):
    return {
        "ActionType": "OK",
        "data": {
            "totalLinks": len(_traces),
            "crossPhaseLinks": 0,
            "coveredPhases": 2,
            "totalPhases": 9,
            "phaseCoverage": {},
            "matrix": {},
            "links": [],
        },
    }


@app.put("/modelling/traceability/update/{traceId}")
async def update_trace(traceId: str, body: dict = Body(...)):
    for t in _traces:
        if t["_id"] == traceId:
            patch = body.get("patch", body)
            for k in ("name", "description", "source", "targets"):
                if k in patch:
                    t[k] = patch[k]
            return {"ActionType": "OK", "data": {"acknowledged": True, "modifiedCount": 1}}
    return {"ActionType": "ERROR", "message": "Trace not found"}


@app.put("/modelling/traceability/addTarget/{traceId}")
async def add_trace_target(traceId: str, body: dict = Body(...)):
    for t in _traces:
        if t["_id"] == traceId:
            target_id = body.get("targetID", "")
            if target_id and target_id not in t.get("targets", []):
                t["targets"].append(target_id)
            return {"ActionType": "OK", "data": t}
    return {"ActionType": "ERROR", "message": "Trace not found"}


@app.delete("/modelling/traceability/removeTarget/{traceId}")
async def remove_trace_target(traceId: str, body: dict = Body(...)):
    for t in _traces:
        if t["_id"] == traceId:
            target_id = body.get("targetID", "")
            if target_id in t.get("targets", []):
                t["targets"].remove(target_id)
            return {"ActionType": "OK", "data": t}
    return {"ActionType": "ERROR", "message": "Trace not found"}


@app.post("/modelling/traceability/resolveElements")
async def resolve_elements(body: dict = Body(...)):
    ids = body.get("ids", [])
    resolved = []
    for eid in ids:
        if "row" in eid:
            resolved.append({"id": eid, "type": "FMEARow", "name": "Item — Failure Mode"})
        elif "req" in eid:
            resolved.append({"id": eid, "type": "SRequirementDefinition", "name": f"REQ-{eid[-3:]}"})
        elif "part" in eid:
            resolved.append({"id": eid, "type": "SPartDefinition", "name": f"Part-{eid[-3:]}"})
        else:
            resolved.append({"id": eid, "type": "SElement", "name": f"Element-{eid[:6]}"})
    return {"ActionType": "OK", "data": resolved}


@app.delete("/modelling/traceability/delete/{traceId}")
async def delete_trace(traceId: str):
    global _traces
    _traces[:] = [t for t in _traces if t["_id"] != traceId]
    return {"ActionType": "OK", "data": None}


@app.delete("/modelling/traceability/deleteByEntity/{entityID}")
async def delete_traces_by_entity(entityID: str):
    global _traces
    as_source = [t for t in _traces if t.get("source") == entityID]
    as_target = [t for t in _traces if entityID in t.get("targets", [])]
    _traces[:] = [t for t in _traces if t.get("source") != entityID and entityID not in t.get("targets", [])]
    return {"ActionType": "OK", "data": {"deletedAsSource": len(as_source), "deletedAsTarget": len(as_target)}}


# ═══════════════════════════════════════════════════════════════════════
# EOL proxy
# ═══════════════════════════════════════════════════════════════════════

@app.post("/ai/eol")
async def eol_proxy(body: dict = Body(...)):
    return {"output": "mock-eol-output\n"}
