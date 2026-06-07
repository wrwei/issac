"""Comprehensive integration tests against mock Principia backend.

Covers endpoints not yet tested in test_against_mock.py and test_mock_mutations.py:
- FMEA list endpoints
- FMEA row trace endpoints
- FMEA collaborator endpoints
- Traceability list-by-* endpoints
- Traceability entity endpoints
- Traceability update/addTarget/removeTarget
- Component profile individual operations
- FMEA review endpoints
- Edge cases and error paths
"""

import pytest
import asyncio
from httpx import AsyncClient, ASGITransport
from mock_principia.main import app as mock_app, _reset


@pytest.fixture(autouse=True)
def reset_mock():
    """Reset mock state before each test."""
    _reset()


async def _client():
    transport = ASGITransport(app=mock_app)
    return AsyncClient(transport=transport, base_url="http://node")


async def _get(path, params=None):
    async with await _client() as ac:
        r = await ac.get(path, params=params)
        return r.status_code, r.json()


async def _post(path, body=None):
    async with await _client() as ac:
        r = await ac.post(path, json=body or {})
        return r.status_code, r.json()


async def _put(path, body=None):
    async with await _client() as ac:
        r = await ac.put(path, json=body or {})
        return r.status_code, r.json()


async def _patch(path, body=None):
    async with await _client() as ac:
        r = await ac.patch(path, json=body or {})
        return r.status_code, r.json()


async def _delete(path, body=None):
    async with await _client() as ac:
        r = await ac.request("DELETE", path, json=body)
        return r.status_code, r.json() if r.content else {}


# ── FMEA Model endpoints ──────────────────────────────────────────────────

class TestFmeaModelEndpoints:
    @pytest.mark.asyncio
    async def test_get_fmea_by_id(self):
        status, data = await _get("/modelling/fmea/model/fmea-001")
        assert status == 200
        assert data["ActionType"] == "OK"
        assert data["data"]["name"] == "Braking System FMEA"

    @pytest.mark.asyncio
    async def test_get_fmea_by_id_not_found(self):
        status, data = await _get("/modelling/fmea/model/nonexistent")
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_get_fmea_bulk_not_found(self):
        status, data = await _get("/modelling/fmea/model/nonexistent/bulk")
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_list_fmeas_by_owner(self):
        status, data = await _get("/modelling/fmea/model/getbyowner/user-001")
        assert status == 200
        assert data["ActionType"] == "OK"
        assert isinstance(data["data"], list)
        # user-001 owns 2 FMEAs in fixtures
        assert len(data["data"]) == 2

    @pytest.mark.asyncio
    async def test_list_fmeas_by_collaborator_empty(self):
        status, data = await _get("/modelling/fmea/model/getbycollaborator/user-001")
        assert isinstance(data["data"], list)

    @pytest.mark.asyncio
    async def test_update_fmea_not_found(self):
        status, data = await _put(
            "/modelling/fmea/model/nonexistent",
            {"patch": {"name": "New Name"}},
        )
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_add_collaborator_not_found(self):
        status, data = await _put(
            "/modelling/fmea/model/nonexistent/addcollaborator",
            {"userId": "user-003"},
        )
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_remove_collaborator_not_found(self):
        status, data = await _delete(
            "/modelling/fmea/model/nonexistent/removecollaborator/user-003"
        )
        assert data["ActionType"] == "ERROR"


# ── FMEA Row endpoints ────────────────────────────────────────────────────

class TestFmeaRowEndpoints:
    @pytest.mark.asyncio
    async def test_get_row_traces(self):
        status, data = await _get("/modelling/fmea/row/row-001/traces")
        assert status == 200
        assert data["ActionType"] == "OK"
        assert isinstance(data["data"], list)

    @pytest.mark.asyncio
    async def test_add_row_trace(self):
        status, data = await _post(
            "/modelling/fmea/row/row-001/traces",
            {"targetId": "elem-req-001", "projectId": "proj-001"},
        )
        assert status == 200
        assert data["ActionType"] == "OK"

    @pytest.mark.asyncio
    async def test_remove_row_trace(self):
        status, data = await _delete(
            "/modelling/fmea/row/row-001/traces/elem-req-001"
        )
        assert status == 200
        assert data["ActionType"] == "OK"

    @pytest.mark.asyncio
    async def test_update_row_not_found(self):
        status, data = await _put(
            "/modelling/fmea/row/nonexistent",
            {"fields": {"itemLabel": "New"}},
        )
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_set_row_order_not_found(self):
        status, data = await _put(
            "/modelling/fmea/row/nonexistent/order",
            {"newOrder": 5},
        )
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_delete_row_not_found(self):
        status, data = await _delete("/modelling/fmea/row/nonexistent")
        assert data["ActionType"] == "OK"  # Delete is idempotent


# ── Traceability endpoints ────────────────────────────────────────────────

class TestTraceabilityEndpoints:
    @pytest.mark.asyncio
    async def test_list_traces_by_project(self):
        status, data = await _get("/modelling/traceability/getByProject/proj-001")
        assert status == 200
        assert data["ActionType"] == "OK"

    @pytest.mark.asyncio
    async def test_list_traces_by_source(self):
        status, data = await _get("/modelling/traceability/getBySource/elem-req-001")
        assert status == 200
        assert data["ActionType"] == "OK"

    @pytest.mark.asyncio
    async def test_list_traces_by_target(self):
        status, data = await _get("/modelling/traceability/getByTarget/elem-row-001")
        assert status == 200
        assert data["ActionType"] == "OK"

    @pytest.mark.asyncio
    async def test_list_traces_by_entity(self):
        status, data = await _get("/modelling/traceability/getByEntity/elem-req-001")
        assert status == 200
        assert data["ActionType"] == "OK"
        assert "asSource" in data["data"]
        assert "asTarget" in data["data"]

    @pytest.mark.asyncio
    async def test_get_trace_not_found(self):
        status, data = await _get("/modelling/traceability/get/nonexistent")
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_update_trace_not_found(self):
        status, data = await _put(
            "/modelling/traceability/update/nonexistent",
            {"patch": {"name": "Updated"}},
        )
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_add_target_not_found(self):
        status, data = await _put(
            "/modelling/traceability/addTarget/nonexistent",
            {"targetID": "elem-001"},
        )
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_remove_target_not_found(self):
        status, data = await _delete(
            "/modelling/traceability/removeTarget/nonexistent",
            body={"targetID": "elem-001"},
        )
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_delete_trace_not_found(self):
        status, data = await _delete("/modelling/traceability/delete/nonexistent")
        assert data["ActionType"] == "OK"  # Idempotent

    @pytest.mark.asyncio
    async def test_delete_traces_by_entity_nonexistent(self):
        status, data = await _delete(
            "/modelling/traceability/deleteByEntity/nonexistent"
        )
        assert status == 200
        assert data["data"]["deletedAsSource"] == 0
        assert data["data"]["deletedAsTarget"] == 0

    @pytest.mark.asyncio
    async def test_digital_thread(self):
        status, data = await _get("/modelling/traceability/digitalThread/proj-001")
        assert status == 200
        assert data["ActionType"] == "OK"
        assert "totalLinks" in data["data"]

    @pytest.mark.asyncio
    async def test_resolve_elements_with_empty_ids(self):
        status, data = await _post(
            "/modelling/traceability/resolveElements",
            {"ids": []},
        )
        assert status == 200
        assert data["data"] == []


# ── FMEA Component Profile endpoints ──────────────────────────────────────

class TestComponentProfileEndpoints:
    @pytest.mark.asyncio
    async def test_list_profiles_empty_project(self):
        status, data = await _get(
            "/modelling/fmea/component-profile/", {"projectId": "nonexistent"}
        )
        assert status == 200
        assert data["data"] == []

    @pytest.mark.asyncio
    async def test_delete_profile_not_found(self):
        status, data = await _delete("/modelling/fmea/component-profile/nonexistent")
        assert status == 200
        assert data["ActionType"] == "OK"  # Idempotent


# ── FMEA Review endpoints ─────────────────────────────────────────────────

class TestFmeaReviewEndpoints:
    @pytest.mark.asyncio
    async def test_list_reviews_empty(self):
        status, data = await _get(
            "/modelling/fmea/review/", {"fmeaId": "nonexistent"}
        )
        assert status == 200
        assert data["ActionType"] == "OK"
        assert data["data"] == []

    @pytest.mark.asyncio
    async def test_get_review_not_found(self):
        status, data = await _get("/modelling/fmea/review/nonexistent")
        assert data["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_set_finding_status_review_not_found(self):
        status, data = await _patch(
            "/modelling/fmea/review/nonexistent/finding/f1",
            {"status": "accepted"},
        )
        assert data["ActionType"] == "ERROR"


# ── Projects endpoints ────────────────────────────────────────────────────

class TestProjectEndpoints:
    @pytest.mark.asyncio
    async def test_get_project_by_name_not_found(self):
        status, data = await _get("/user/project/getByName/NonexistentProject")
        assert status == 200
        assert data["ActionType"] == "OK"
        assert data["data"] is None

    @pytest.mark.asyncio
    async def test_get_project_not_found(self):
        status, data = await _get("/user/project/get/nonexistent")
        assert status == 200
        assert data["ActionType"] == "OK"
        assert data["data"] is None


# ── EOL endpoints ─────────────────────────────────────────────────────────

class TestEolEndpoints:
    @pytest.mark.asyncio
    async def test_eol_sysml_with_model_id(self):
        status, data = await _post(
            "/ai/eol",
            {
                "language": "eol",
                "program": "println('hi');",
                "sysmlModelId": "sysml-model-001",
            },
        )
        assert status == 200
        assert "output" in data

    @pytest.mark.asyncio
    async def test_eol_gsn_with_model_id(self):
        status, data = await _post(
            "/ai/eol",
            {
                "language": "eol",
                "program": "println('test');",
                "gsnModelId": "gsn-model-001",
            },
        )
        assert status == 200
        assert "output" in data

    @pytest.mark.asyncio
    async def test_eol_with_both_model_ids(self):
        """EOL with both sysml and gsn model IDs (edge case)."""
        status, data = await _post(
            "/ai/eol",
            {
                "language": "eol",
                "program": "println('x');",
                "sysmlModelId": "s1",
                "gsnModelId": "g1",
            },
        )
        assert status == 200

    @pytest.mark.asyncio
    async def test_eol_empty_program(self):
        status, data = await _post(
            "/ai/eol",
            {"language": "eol", "program": ""},
        )
        assert status == 200


# ── Mutation + verification round-trips ───────────────────────────────────

class TestRoundTrips:
    @pytest.mark.asyncio
    async def test_fmea_full_lifecycle(self):
        """Complete FMEA lifecycle: create → read → update → add rows → delete."""
        # Create
        _, create_resp = await _post(
            "/modelling/fmea/model/",
            {"name": "Lifecycle Test", "description": "Full lifecycle", "analysisKind": "FMEA"},
        )
        fmea_id = create_resp["data"]["_id"]
        assert fmea_id is not None

        # Read (non-bulk)
        _, read_resp = await _get(f"/modelling/fmea/model/{fmea_id}")
        assert read_resp["data"]["name"] == "Lifecycle Test"

        # Update
        _, update_resp = await _put(
            f"/modelling/fmea/model/{fmea_id}",
            {"patch": {"name": "Lifecycle Test Updated"}},
        )
        assert update_resp["data"]["name"] == "Lifecycle Test Updated"

        # Add a row
        _, row_resp = await _post(
            "/modelling/fmea/row/",
            {"fmeaModel": fmea_id, "rowOrder": 1, "itemLabel": "Test Row", "severity": 5, "occurrence": 3, "detection": 2},
        )
        row_id = row_resp["data"]["_id"]
        assert row_id is not None
        assert row_resp["data"]["rpn"] == 30  # 5*3*2

        # Read bulk (should include row)
        _, bulk_resp = await _get(f"/modelling/fmea/model/{fmea_id}/bulk")
        assert len(bulk_resp["data"]["rows"]) >= 1

        # Delete row
        _, del_row_resp = await _delete(f"/modelling/fmea/row/{row_id}")
        assert del_row_resp["ActionType"] == "OK"

        # Delete FMEA
        _, del_resp = await _delete(f"/modelling/fmea/model/{fmea_id}")
        assert del_resp["ActionType"] == "OK"

        # Verify deletion
        _, verify_resp = await _get(f"/modelling/fmea/model/{fmea_id}")
        assert verify_resp["ActionType"] == "ERROR"

    @pytest.mark.asyncio
    async def test_trace_full_lifecycle(self):
        """Complete traceability lifecycle."""
        # Create
        _, create_resp = await _post(
            "/modelling/traceability/add",
            {
                "source": "elem-src",
                "targets": ["elem-tgt-1"],
                "projectID": "proj-001",
                "name": "Test Trace",
                "description": "Testing lifecycle",
            },
        )
        trace_id = create_resp["data"]["_id"]

        # Read
        _, read_resp = await _get(f"/modelling/traceability/get/{trace_id}")
        assert read_resp["data"]["name"] == "Test Trace"

        # Update
        _, update_resp = await _put(
            f"/modelling/traceability/update/{trace_id}",
            {"patch": {"name": "Updated Trace"}},
        )
        assert update_resp["ActionType"] == "OK"

        # Add target
        _, add_tgt_resp = await _put(
            f"/modelling/traceability/addTarget/{trace_id}",
            {"targetID": "elem-tgt-2"},
        )
        assert "elem-tgt-2" in add_tgt_resp["data"]["targets"]

        # Remove target
        _, rm_tgt_resp = await _delete(
            f"/modelling/traceability/removeTarget/{trace_id}",
            body={"targetID": "elem-tgt-2"},
        )
        assert "elem-tgt-2" not in rm_tgt_resp["data"]["targets"]

        # Delete
        _, del_resp = await _delete(f"/modelling/traceability/delete/{trace_id}")
        assert del_resp["ActionType"] == "OK"


# ── Concurrent operations ─────────────────────────────────────────────────

class TestConcurrentOperations:
    @pytest.mark.asyncio
    async def test_concurrent_reads(self):
        """Multiple concurrent reads should all succeed."""
        async def read_project(i):
            async with await _client() as ac:
                r = await ac.get("/user/project/get/proj-001")
                return r.status_code

        results = await asyncio.gather(*(read_project(i) for i in range(10)))
        assert all(s == 200 for s in results)

    @pytest.mark.asyncio
    async def test_concurrent_writes(self):
        """Multiple concurrent creates should all succeed."""
        async def create_project(i):
            async with await _client() as ac:
                r = await ac.post(
                    "/user/project/add/user-001",
                    json={"name": f"Concurrent Project {i}"},
                )
                return r.status_code, r.json()

        results = await asyncio.gather(*(create_project(i) for i in range(5)))
        assert all(s == 200 for s, _ in results)
        # All should have unique IDs
        ids = [data["data"]["_id"] for _, data in results]
        assert len(set(ids)) == 5
