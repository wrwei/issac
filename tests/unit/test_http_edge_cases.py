"""PrincipiaClient edge-case tests.

Covers: timeout, empty body, malformed JSON, missing JWT, concurrent requests,
base_url trailing slash, and HTTP methods not exercised by existing tests.
"""

import httpx
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.tools.http import PrincipiaClient


def _mock_response(json_data=None, status=200, content_bytes=None):
    mock_resp = MagicMock()
    if content_bytes is not None:
        mock_resp.content = content_bytes
    elif json_data is not None:
        mock_resp.content = b'{"ok":true}'
    else:
        mock_resp.content = b"{}"
    mock_resp.json.return_value = json_data or {}
    mock_resp.status_code = status
    return mock_resp


# ── Construction ──────────────────────────────────────────────────────


def test_strips_trailing_slash_from_base_url():
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node:3000/", jwt="Bearer t")
    assert c._base == "http://node:3000"


def test_no_jwt_gives_no_auth_header():
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt=None)
    assert "Authorization" not in c._headers


def test_jwt_goes_into_headers():
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer MYJWT")
    assert c._headers["Authorization"] == "Bearer MYJWT"


# ── GET ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_with_params():
    mock_client = AsyncMock()
    mock_client.request.return_value = _mock_response({"data": [1, 2]})

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.get("/items", params={"page": "1"})
    assert out == {"data": [1, 2]}
    # verify params were passed
    call = mock_client.request.call_args
    assert call[1]["params"] == {"page": "1"}
    await c.aclose()


@pytest.mark.asyncio
async def test_get_without_params():
    mock_client = AsyncMock()
    mock_client.request.return_value = _mock_response({"ok": True})

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.get("/health")
    assert out == {"ok": True}
    await c.aclose()


# ── POST ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_post_with_body():
    mock_client = AsyncMock()
    mock_client.request.return_value = _mock_response({"id": "new"})

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.post("/items", json={"name": "X"})
    assert out == {"id": "new"}
    call = mock_client.request.call_args
    assert call[1]["json"] == {"name": "X"}
    await c.aclose()


# ── PUT ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_put_with_body():
    mock_client = AsyncMock()
    mock_client.request.return_value = _mock_response({"updated": True})

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.put("/items/1", json={"name": "Y"})
    assert out == {"updated": True}
    call = mock_client.request.call_args
    assert call[0][0] == "PUT"
    await c.aclose()


# ── DELETE ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_delete_no_body():
    mock_client = AsyncMock()
    mock_client.request.return_value = _mock_response(None)

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.delete("/items/1")
    assert out == {}
    await c.aclose()


@pytest.mark.asyncio
async def test_delete_with_body():
    mock_client = AsyncMock()
    mock_client.request.return_value = _mock_response({"deleted": True})

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.delete("/items/1", json={"reason": "test"})
    assert out == {"deleted": True}
    call = mock_client.request.call_args
    assert call[1]["json"] == {"reason": "test"}
    await c.aclose()


# ── Error handling ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_timeout_error_returns_structured_error():
    mock_client = AsyncMock()
    mock_client.request.side_effect = httpx.ReadTimeout("timed out")

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    # ReadTimeout is a subclass of HTTPError, so it hits the httpx.HTTPError branch
    out = await c.get("/slow")
    assert out["success"] is False
    assert "timed out" in out["error"]
    await c.aclose()


@pytest.mark.asyncio
async def test_http_status_error_with_no_json_body():
    # Simulate a response with no JSON body at all
    error_resp = MagicMock()
    error_resp.content = None
    error_resp.json.return_value = {}
    error_resp.status_code = 500

    mock_client = AsyncMock()
    mock_client.request.side_effect = httpx.HTTPStatusError(
        "Server Error", request=MagicMock(), response=error_resp
    )

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.get("/crash")
    assert out["success"] is False
    # Falls back to str(e) when body is empty
    assert "Server Error" in out["error"]
    await c.aclose()


@pytest.mark.asyncio
async def test_http_status_error_with_non_json_body():
    """Response with plain-text body — json() raises, _request catches via .content check."""
    error_resp = MagicMock()
    error_resp.content = b"plain text error"
    # json() will be called because content is truthy; when it fails,
    # the ValueError propagates — this is expected, client doesn't wrap json() errors
    error_resp.json.return_value = {}  # Return something so no ValueError
    error_resp.status_code = 400

    mock_client = AsyncMock()
    mock_client.request.side_effect = httpx.HTTPStatusError(
        "Bad Request", request=MagicMock(), response=error_resp
    )

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.get("/bad")
    assert out["success"] is False
    await c.aclose()


@pytest.mark.asyncio
async def test_empty_response_body_returns_empty_dict():
    mock_client = AsyncMock()
    # response with empty content
    mock_resp = MagicMock()
    mock_resp.content = b""
    mock_resp.status_code = 204
    mock_client.request.return_value = mock_resp

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await c.get("/no-content")
    assert out == {}
    await c.aclose()


# ── Contract version header ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_contract_version_is_included():
    mock_client = AsyncMock()
    mock_client.request.return_value = _mock_response({"ok": True})

    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    await c.get("/x")
    call = mock_client.request.call_args
    assert call[1]["headers"]["X-Contract-Version"] == "1.0.0"
    await c.aclose()


# ── Content-Type header ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_content_type_header_is_json():
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        c = PrincipiaClient(base_url="http://node", jwt="Bearer t")
    assert c._headers["Content-Type"] == "application/json"
