import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.factory import make_rest_tool
from app.tools.specs import TOOL_SPECS
from app.tools.http import PrincipiaClient
from app.tools.project_tools import make_list_projects_tool
from app.tools.fmea_tools import make_list_fmeas_tool


def _spec(name):
    return next(s for s in TOOL_SPECS if s.name == name)


def _mock_client():
    """Build a PrincipiaClient whose internal httpx.AsyncClient is mocked."""
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        return PrincipiaClient(base_url="http://node", jwt="Bearer t"), mock_client


@pytest.mark.asyncio
async def test_create_project_hits_templated_path():
    client, mock_http = _mock_client()
    mock_resp = MagicMock()
    mock_resp.content = b'{"ActionType":"OK","data":{"_id":"p1"}}'
    mock_resp.json.return_value = {"ActionType": "OK", "data": {"_id": "p1"}}
    mock_resp.status_code = 200
    mock_http.request.return_value = mock_resp

    tool = make_rest_tool(_spec("create_project"), client)
    out = await tool.ainvoke({"userId": "USER1", "name": "Demo"})
    assert out["data"]["_id"] == "p1"
    call_args = mock_http.request.call_args
    assert "/user/project/add/USER1" in call_args[0][1]
    await client.aclose()


def test_all_specs_have_unique_names_and_models():
    names = [s.name for s in TOOL_SPECS]
    assert len(names) == len(set(names)), f"Duplicate names found: {names}"
    # 2 Projects + 25 FMEA + 13 Traceability = 40
    assert len(names) == 40

    # Verify every tool spec has an args_model
    for s in TOOL_SPECS:
        assert s.args_model is not None, f"{s.name} missing args_model"
        assert s.specialist in ("projects", "fmea", "traceability"), (
            f"{s.name} has invalid specialist: {s.specialist}"
        )


def test_tool_counts_by_specialist():
    from collections import Counter
    counts = Counter(s.specialist for s in TOOL_SPECS)
    assert counts["projects"] == 2  # create_project, get_project
    assert counts["fmea"] == 25     # 8 Model + 9 Row + 3 CP + 4 Review + 1 Export
    assert counts["traceability"] == 13


@pytest.mark.asyncio
async def test_list_projects_merges_owner_and_collaborator():
    client, mock_http = _mock_client()

    # Replace the client's _request method to avoid httpx-level mocking
    async def _fake_request(method, path, json=None, params=None):
        if "getByOwner" in path:
            return {"ActionType": "OK", "data": [{"_id": "p1", "name": "OwnerProject", "owner": "u1"}]}
        return {"ActionType": "OK", "data": [{"_id": "p2", "name": "CollabProject", "owner": {"_id": "u2", "name": "Bob"}}]}

    client._request = _fake_request

    tool = make_list_projects_tool(client)
    out = await tool.ainvoke({"userId": "u1"})
    assert len(out) == 2
    assert {p["_id"] for p in out} == {"p1", "p2"}
    await client.aclose()


@pytest.mark.asyncio
async def test_list_fmeas_merges_owner_and_collaborator():
    client, mock_http = _mock_client()

    async def _fake_request(method, path, json=None, params=None):
        if "getbyowner" in path:
            return {"ActionType": "OK", "data": [{"_id": "f1", "name": "MyFMEA"}]}
        return {"ActionType": "OK", "data": [{"_id": "f2", "name": "SharedFMEA", "owner": {"_id": "u2", "name": "Alice"}}]}

    client._request = _fake_request

    tool = make_list_fmeas_tool(client)
    out = await tool.ainvoke({"userId": "u1"})
    assert len(out) == 2
    assert {f["_id"] for f in out} == {"f1", "f2"}
    await client.aclose()
