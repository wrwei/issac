"""Mock backend mutation correctness tests.

Covers: state reset, CRUD round-trips, cascade behavior, concurrent operations,
and edge cases in the mock that the agent depends on.
"""

import pytest
from httpx import AsyncClient, ASGITransport
from mock_principia.main import app as mock_app, _reset


@pytest.fixture(autouse=True)
def reset_mock():
    _reset()


async def _client():
    transport = ASGITransport(app=mock_app)
    return AsyncClient(transport=transport, base_url="http://node")


# ── State reset ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_reset_restores_fixtures():
    async with await _client() as ac:
        # Mutate: delete a project
        await ac.delete("/modelling/fmea/model/fmea-001")
        # Reset
        await ac.post("/reset")
        # Project should be back
        r = await ac.get("/modelling/fmea/model/fmea-001/bulk")
        assert r.json()["ActionType"] == "OK"
        assert r.json()["data"]["name"] == "Braking System FMEA"


# ── Project CRUD round-trip ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_project_create_read_roundtrip():
    async with await _client() as ac:
        # Create
        r = await ac.post("/user/project/add/user-001", json={"name": "Test", "description": "desc"})
        pid = r.json()["data"]["_id"]

        # Read
        r2 = await ac.get(f"/user/project/get/{pid}")
        assert r2.json()["data"]["name"] == "Test"

        # Read by name
        r3 = await ac.get("/user/project/getByName/Test")
        assert r3.json()["data"]["_id"] == pid


# ── FMEA CRUD round-trip ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_fmea_create_read_delete_roundtrip():
    async with await _client() as ac:
        # Create
        r = await ac.post("/modelling/fmea/model/", json={
            "name": "Temp FMEA",
            "analysisKind": "FMECA",
        })
        fid = r.json()["data"]["_id"]
        assert r.json()["data"]["analysisKind"] == "FMECA"

        # Read
        r2 = await ac.get(f"/modelling/fmea/model/{fid}")
        assert r2.json()["data"]["name"] == "Temp FMEA"

        # Update
        r3 = await ac.put(f"/modelling/fmea/model/{fid}", json={
            "patch": {"name": "Renamed FMEA"}
        })
        assert r3.json()["data"]["name"] == "Renamed FMEA"

        # Delete
        r4 = await ac.delete(f"/modelling/fmea/model/{fid}")
        assert r4.json()["ActionType"] == "OK"

        # Verify deleted
        r5 = await ac.get(f"/modelling/fmea/model/{fid}")
        assert r5.json()["ActionType"] == "ERROR"


# ── FMEA row CRUD round-trip ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_fmea_row_create_update_delete_roundtrip():
    async with await _client() as ac:
        # Create
        r = await ac.post("/modelling/fmea/row/", json={
            "fmeaModel": "fmea-001",
            "rowOrder": 10,
            "itemLabel": "Test Pump",
            "failureMode": "Cavitation",
            "severity": 7,
            "occurrence": 4,
            "detection": 3,
        })
        assert r.json()["ActionType"] == "OK"
        row_id = r.json()["data"]["_id"]
        assert r.json()["data"]["rpn"] == 84  # 7*4*3

        # Verify it appears in FMEA bulk
        r_bulk = await ac.get("/modelling/fmea/model/fmea-001/bulk")
        rows = r_bulk.json()["data"]["rows"]
        assert any(r["_id"] == row_id for r in rows)

        # Update
        r2 = await ac.put(f"/modelling/fmea/row/{row_id}", json={
            "fields": {"severity": 3}
        })
        assert r2.json()["ActionType"] == "OK"

        # Delete
        await ac.delete(f"/modelling/fmea/row/{row_id}")

        # Verify gone from bulk
        r_bulk2 = await ac.get("/modelling/fmea/model/fmea-001/bulk")
        rows2 = r_bulk2.json()["data"]["rows"]
        assert not any(r["_id"] == row_id for r in rows2)


# ── FMEA row reorder ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_set_fmea_row_order():
    async with await _client() as ac:
        r = await ac.put("/modelling/fmea/row/row-001/order", json={"newOrder": 99})
        assert r.json()["ActionType"] == "OK"
        assert r.json()["data"]["rowOrder"] == 99


@pytest.mark.asyncio
async def test_set_fmea_row_order_nonexistent():
    async with await _client() as ac:
        r = await ac.put("/modelling/fmea/row/noexist/order", json={"newOrder": 1})
        assert r.json()["ActionType"] == "ERROR"


# ── Bulk operations ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_bulk_create_rows():
    async with await _client() as ac:
        r = await ac.post("/modelling/fmea/row/bulk-create", json={
            "fmeaModel": "fmea-001",
            "rows": [
                {"itemLabel": "Bulk A", "failureMode": "FM-A", "severity": 5, "occurrence": 3, "detection": 2},
                {"itemLabel": "Bulk B", "failureMode": "FM-B", "severity": 4, "occurrence": 2, "detection": 1},
            ],
        })
        assert r.json()["ActionType"] == "OK"
        assert len(r.json()["data"]) == 2


@pytest.mark.asyncio
async def test_bulk_update_rows():
    async with await _client() as ac:
        r = await ac.post("/modelling/fmea/row/bulk-update", json={
            "entries": [
                {"id": "row-001", "fields": {"itemLabel": "Updated Caliper"}},
            ],
        })
        assert r.json()["ActionType"] == "OK"
        assert r.json()["data"][0]["itemLabel"] == "Updated Caliper"


# ── FMEA Export ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_export_fmea_invalid_format():
    async with await _client() as ac:
        r = await ac.get("/modelling/fmea/export/fmea-001?format=pdf")
        assert r.json()["ActionType"] == "ERROR"


@pytest.mark.asyncio
async def test_export_fmea_xlsx():
    async with await _client() as ac:
        r = await ac.get("/modelling/fmea/export/fmea-001?format=xlsx")
        assert r.status_code == 200


@pytest.mark.asyncio
async def test_export_fmea_docx():
    async with await _client() as ac:
        r = await ac.get("/modelling/fmea/export/fmea-001?format=docx")
        assert r.status_code == 200


# ── Collaborator operations ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_add_remove_fmea_collaborator():
    async with await _client() as ac:
        # Add
        r = await ac.put("/modelling/fmea/model/fmea-001/addcollaborator", json={"userId": "user-003"})
        assert r.json()["ActionType"] == "OK"
        assert "user-003" in r.json()["data"]["collaborators"]

        # Add again (idempotent)
        r2 = await ac.put("/modelling/fmea/model/fmea-001/addcollaborator", json={"userId": "user-003"})
        assert r2.json()["data"]["collaborators"].count("user-003") == 1

        # Remove
        r3 = await ac.delete("/modelling/fmea/model/fmea-001/removecollaborator/user-003")
        assert "user-003" not in r3.json()["data"]["collaborators"]


# ── FMEA Review flow ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_fmea_review_list_and_set_status():
    async with await _client() as ac:
        # Start review
        r = await ac.post("/modelling/fmea/review/", json={"fmeaId": "fmea-001"})
        review_id = r.json()["data"]["_id"]
        finding_id = r.json()["data"]["findings"][0]["_id"]

        # List reviews
        r2 = await ac.get("/modelling/fmea/review/?fmeaId=fmea-001")
        assert len(r2.json()["data"]) >= 1

        # Get single review
        r3 = await ac.get(f"/modelling/fmea/review/{review_id}")
        assert r3.json()["data"]["status"] == "complete"

        # Set finding status
        r4 = await ac.patch(
            f"/modelling/fmea/review/{review_id}/finding/{finding_id}",
            json={"status": "accepted"},
        )
        assert r4.json()["data"]["status"] == "accepted"


# ── Traceability round-trip ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_trace_create_update_delete():
    async with await _client() as ac:
        # Create
        r = await ac.post("/modelling/traceability/add", json={
            "source": "elem-req-003",
            "targets": ["elem-row-001", "elem-row-002"],
            "projectID": "proj-001",
            "name": "Test Trace",
        })
        trace_id = r.json()["data"]["_id"]
        assert r.json()["data"]["source"] == "elem-req-003"

        # Get
        r2 = await ac.get(f"/modelling/traceability/get/{trace_id}")
        assert r2.json()["data"]["name"] == "Test Trace"

        # Update
        r3 = await ac.put(f"/modelling/traceability/update/{trace_id}", json={
            "patch": {"name": "Renamed Trace"}
        })
        assert r3.json()["data"]["acknowledged"] is True

        # Add target
        r4 = await ac.put(f"/modelling/traceability/addTarget/{trace_id}", json={
            "targetID": "elem-new-target",
        })
        assert "elem-new-target" in r4.json()["data"]["targets"]

        # Remove target (DELETE with body — pass via content)
        import json
        r5 = await ac.request(
            "DELETE",
            f"/modelling/traceability/removeTarget/{trace_id}",
            content=json.dumps({"targetID": "elem-new-target"}),
            headers={"Content-Type": "application/json"},
        )
        assert "elem-new-target" not in r5.json()["data"]["targets"]

        # Delete
        await ac.delete(f"/modelling/traceability/delete/{trace_id}")
        r6 = await ac.get(f"/modelling/traceability/get/{trace_id}")
        assert r6.json()["ActionType"] == "ERROR"


# ── Delete traces by entity ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_delete_traces_by_entity():
    async with await _client() as ac:
        r = await ac.delete("/modelling/traceability/deleteByEntity/elem-req-001")
        assert r.json()["ActionType"] == "OK"
        # trace-001 has source=elem-req-001, so it should be deleted
        r2 = await ac.get("/modelling/traceability/get/trace-001")
        assert r2.json()["ActionType"] == "ERROR"


# ── Digital thread ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_digital_thread():
    async with await _client() as ac:
        r = await ac.get("/modelling/traceability/digitalThread/proj-001")
        assert r.json()["ActionType"] == "OK"
        assert "totalLinks" in r.json()["data"]


# ── Component profiles ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_component_profile_upsert_and_delete():
    async with await _client() as ac:
        # List existing
        r = await ac.get("/modelling/fmea/component-profile/?projectId=proj-001")
        existing = r.json()["data"]
        assert len(existing) == 1  # cp-001 from fixtures

        # Upsert
        r2 = await ac.post("/modelling/fmea/component-profile/upsert-batch", json={
            "projectId": "proj-001",
            "entries": [
                {"partDefinition": "part-new", "fit": 200.0, "failureModes": [{"name": "Wear", "distribution": 1.0}]},
            ],
        })
        assert r2.json()["ActionType"] == "OK"

        # Delete the original
        r3 = await ac.delete("/modelling/fmea/component-profile/cp-001")
        assert r3.json()["ActionType"] == "OK"

        # List again
        r4 = await ac.get("/modelling/fmea/component-profile/?projectId=proj-001")
        assert len(r4.json()["data"]) == 1  # only the new one


# ── List projects by owner/collaborator ──────────────────────────────


@pytest.mark.asyncio
async def test_list_projects_by_owner():
    async with await _client() as ac:
        r = await ac.get("/user/project/getByOwner/user-001")
        assert r.json()["ActionType"] == "OK"
        owned = r.json()["data"]
        assert any(p["name"] == "AV System" for p in owned)


@pytest.mark.asyncio
async def test_list_projects_by_collaborator():
    async with await _client() as ac:
        r = await ac.get("/user/project/getByCollaborator/user-001")
        assert r.json()["ActionType"] == "OK"
        collab = r.json()["data"]
        assert any(p["name"] == "Hydrogen Plant" for p in collab)
