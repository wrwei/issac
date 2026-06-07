"""Factory edge-case tests.

Covers: PATCH method uses POST, path template substitution for multiple params,
None filtering for GET params, and error propagation.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from pydantic import BaseModel, Field as PydanticField

from app.tools.factory import make_rest_tool
from app.tools.specs import ToolSpec
from app.tools.http import PrincipiaClient


def _mock_client():
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        return PrincipiaClient(base_url="http://node", jwt="Bearer t"), mock_client


# ── PATCH method uses POST (as designed) ──────────────────────────────


class PatchArgs(BaseModel):
    id: str
    status: str


@pytest.mark.asyncio
async def test_patch_method_uses_post():
    """PATCH specs should issue POST to the Principia backend (design choice)."""
    client, mock_http = _mock_client()
    mock_http.request.return_value = _ok_resp({"status": "accepted"})

    spec = ToolSpec(
        name="patch_test",
        description="Patch test",
        method="PATCH",
        path_template="/items/{id}",
        path_params=["id"],
        args_model=PatchArgs,
        specialist="test",
    )
    tool = make_rest_tool(spec, client)
    out = await tool.ainvoke({"id": "abc", "status": "accepted"})
    assert out == {"status": "accepted"}

    call = mock_http.request.call_args
    assert call[0][0] == "POST"
    assert "/items/abc" in call[0][1]
    assert call[1]["json"] == {"status": "accepted"}
    await client.aclose()


# ── Multiple path param substitution ──────────────────────────────────


class MultiParamArgs(BaseModel):
    reviewId: str
    findingId: str
    status: str


@pytest.mark.asyncio
async def test_multiple_path_params_are_substituted():
    client, mock_http = _mock_client()
    mock_http.request.return_value = _ok_resp({"updated": True})

    spec = ToolSpec(
        name="multi_param",
        description="Test multi-param substitution",
        method="PUT",
        path_template="/review/{reviewId}/finding/{findingId}",
        path_params=["reviewId", "findingId"],
        args_model=MultiParamArgs,
        specialist="test",
    )
    tool = make_rest_tool(spec, client)
    await tool.ainvoke({"reviewId": "r1", "findingId": "f1", "status": "done"})

    call = mock_http.request.call_args
    url = call[0][1]
    assert "/review/r1/finding/f1" in url
    assert call[1]["json"] == {"status": "done"}
    await client.aclose()


# ── None filtering for GET requests ───────────────────────────────────


class OptionalGetArgs(BaseModel):
    projectId: str | None = None
    name: str | None = None


@pytest.mark.asyncio
async def test_get_filters_none_params():
    client, mock_http = _mock_client()
    mock_http.request.return_value = _ok_resp({"data": []})

    spec = ToolSpec(
        name="optional_get",
        description="Test None filtering",
        method="GET",
        path_template="/items",
        path_params=[],
        args_model=OptionalGetArgs,
        specialist="test",
    )
    tool = make_rest_tool(spec, client)
    await tool.ainvoke({"projectId": "p1", "name": None})

    call = mock_http.request.call_args
    assert call[1]["params"] == {"projectId": "p1"}
    assert "name" not in call[1]["params"]
    await client.aclose()


@pytest.mark.asyncio
async def test_get_all_none_params_returns_empty_params():
    client, mock_http = _mock_client()
    mock_http.request.return_value = _ok_resp({"data": []})

    spec = ToolSpec(
        name="all_optional_get",
        description="All optional GET",
        method="GET",
        path_template="/items",
        path_params=[],
        args_model=OptionalGetArgs,
        specialist="test",
    )
    tool = make_rest_tool(spec, client)
    await tool.ainvoke({"projectId": None, "name": None})

    call = mock_http.request.call_args
    # When all params are None, get is called with params=None
    assert call[1]["params"] is None
    await client.aclose()


# ── DELETE with body ──────────────────────────────────────────────────


class DeleteBodyArgs(BaseModel):
    id: str
    targetID: str


@pytest.mark.asyncio
async def test_delete_with_body_filters_none():
    client, mock_http = _mock_client()
    mock_http.request.return_value = _ok_resp({"removed": True})

    spec = ToolSpec(
        name="delete_with_body",
        description="DELETE with body",
        method="DELETE",
        path_template="/items/{id}",
        path_params=["id"],
        args_model=DeleteBodyArgs,
        specialist="test",
    )
    tool = make_rest_tool(spec, client)
    await tool.ainvoke({"id": "abc", "targetID": "t1"})

    call = mock_http.request.call_args
    assert call[0][0] == "DELETE"
    assert "/items/abc" in call[0][1]
    assert call[1]["json"] == {"targetID": "t1"}
    await client.aclose()


# ── PUT with body ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_put_passes_all_kwargs_as_body():
    client, mock_http = _mock_client()
    mock_http.request.return_value = _ok_resp({"updated": True})

    class PutArgs(BaseModel):
        id: str
        patch: dict

    spec = ToolSpec(
        name="put_test",
        description="PUT test",
        method="PUT",
        path_template="/items/{id}",
        path_params=["id"],
        args_model=PutArgs,
        specialist="test",
    )
    tool = make_rest_tool(spec, client)
    await tool.ainvoke({"id": "abc", "patch": {"name": "new"}})

    call = mock_http.request.call_args
    assert call[1]["json"] == {"patch": {"name": "new"}}
    await client.aclose()


# ── POST (default) with body ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_post_passes_all_kwargs():
    client, mock_http = _mock_client()
    mock_http.request.return_value = _ok_resp({"created": True})

    class PostArgs(BaseModel):
        name: str
        description: str | None = None

    spec = ToolSpec(
        name="post_test",
        description="POST test",
        method="POST",
        path_template="/items",
        path_params=[],
        args_model=PostArgs,
        specialist="test",
    )
    tool = make_rest_tool(spec, client)
    await tool.ainvoke({"name": "X", "description": None})

    call = mock_http.request.call_args
    assert call[1]["json"] == {"name": "X", "description": None}
    await client.aclose()


# ── Error propagation ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_tool_propagates_client_error():
    """When the mock client returns a 404, the tool should propagate the error envelope."""
    import httpx
    client, mock_http = _mock_client()

    # Build a response that will trigger raise_for_status → HTTPStatusError
    error_resp = MagicMock()
    error_resp.content = b'{"message":"not found"}'
    error_resp.json.return_value = {"message": "not found"}
    error_resp.status_code = 404
    mock_http.request.side_effect = httpx.HTTPStatusError(
        "Not Found", request=MagicMock(), response=error_resp
    )

    spec = ToolSpec(
        name="may_fail",
        description="May fail",
        method="GET",
        path_template="/items/{id}",
        path_params=["id"],
        args_model=DeleteBodyArgs,
        specialist="test",
    )
    tool = make_rest_tool(spec, client)
    out = await tool.ainvoke({"id": "bad", "targetID": "t1"})
    assert out.get("error") == "not found" or out.get("success") is False
    await client.aclose()


# ── Helpers ───────────────────────────────────────────────────────────


def _ok_resp(data):
    mock_resp = MagicMock()
    import json
    raw = json.dumps(data).encode() if data else b"{}"
    mock_resp.content = raw
    mock_resp.json.return_value = data
    mock_resp.status_code = 200
    return mock_resp


def _err_resp(data, status):
    mock_resp = MagicMock()
    import json
    raw = json.dumps(data).encode()
    mock_resp.content = raw
    mock_resp.json.return_value = data
    mock_resp.status_code = status
    return mock_resp
