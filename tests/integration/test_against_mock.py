"""Integration tests: PrincipiaClient against the mock Principia backend."""

import pytest
from httpx import AsyncClient, ASGITransport
from mock_principia.main import app as mock_app, _reset


@pytest.fixture(autouse=True)
def reset_mock():
    """Reset mock state before each test."""
    _reset()


@pytest.mark.asyncio
async def test_create_project_through_mock():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.post("/user/project/add/user-001", json={"name": "Test Project", "description": "desc"})
    assert r.status_code == 200
    body = r.json()
    assert body["ActionType"] == "OK"
    assert body["data"]["name"] == "Test Project"


@pytest.mark.asyncio
async def test_get_project_through_mock():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.get("/user/project/get/proj-001")
    assert r.status_code == 200
    body = r.json()
    assert body["ActionType"] == "OK"
    assert body["data"]["name"] == "AV System"


@pytest.mark.asyncio
async def test_get_project_not_found_returns_null():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.get("/user/project/get/nonexistent")
    assert r.status_code == 200
    body = r.json()
    assert body["ActionType"] == "OK"
    assert body["data"] is None


@pytest.mark.asyncio
async def test_get_fmea_bulk_through_mock():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.get("/modelling/fmea/model/fmea-001/bulk")
    assert r.status_code == 200
    body = r.json()
    assert body["ActionType"] == "OK"
    assert body["data"]["name"] == "Braking System FMEA"
    assert len(body["data"]["rows"]) == 2


@pytest.mark.asyncio
async def test_create_fmea_row_through_mock():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.post("/modelling/fmea/row/", json={
            "fmeaModel": "fmea-001",
            "rowOrder": 3,
            "itemLabel": "Test Item",
            "failureMode": "Test failure",
            "severity": 5,
            "occurrence": 3,
            "detection": 2,
        })
    assert r.status_code == 200
    body = r.json()
    assert body["ActionType"] == "OK"
    assert body["data"]["rpn"] == 30  # 5 * 3 * 2


@pytest.mark.asyncio
async def test_fmea_export_returns_binary():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.get("/modelling/fmea/export/fmea-001?format=xlsx")
    assert r.status_code == 200
    assert "spreadsheetml" in r.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_eol_proxy_through_mock():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.post("/ai/eol", json={
            "language": "eol",
            "program": "SysML!SPartDefinition.all.size().println();",
            "sysmlModelId": "m1",
        })
    assert r.status_code == 200
    body = r.json()
    assert "mock-eol-output" in body["output"]


@pytest.mark.asyncio
async def test_add_trace_through_mock():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.post("/modelling/traceability/add", json={
            "source": "elem-req-002",
            "targets": ["elem-row-002"],
            "projectID": "proj-001",
            "name": "Test Link",
        })
    assert r.status_code == 200
    body = r.json()
    assert body["ActionType"] == "OK"
    assert body["data"]["name"] == "Test Link"


@pytest.mark.asyncio
async def test_resolve_elements_through_mock():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.post("/modelling/traceability/resolveElements", json={
            "ids": ["elem-row-001", "elem-req-001", "elem-part-001"],
        })
    assert r.status_code == 200
    body = r.json()
    assert len(body["data"]) == 3
    assert body["data"][0]["type"] == "FMEARow"


@pytest.mark.asyncio
async def test_start_fmea_review_through_mock():
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://node") as ac:
        r = await ac.post("/modelling/fmea/review/", json={"fmeaId": "fmea-001"})
    assert r.status_code == 200
    body = r.json()
    assert body["ActionType"] == "OK"
    assert body["data"]["status"] == "complete"
    assert len(body["data"]["findings"]) == 1
