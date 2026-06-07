import httpx
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.http import PrincipiaClient


def _mock_response(json_data, status=200):
    mock_resp = MagicMock()
    mock_resp.content = httpx._content.json_dumps(json_data).encode() if json_data else b"{}"
    mock_resp.json.return_value = json_data
    mock_resp.status_code = status
    return mock_resp


@pytest.mark.asyncio
async def test_forwards_jwt_and_returns_json():
    resp = _mock_response({"id": "p1"})
    mock_client = AsyncMock()
    mock_client.request.return_value = resp

    with patch("httpx.AsyncClient", return_value=mock_client):
        client = PrincipiaClient(base_url="http://node", jwt="Bearer USERJWT")

    out = await client.post("/modelling/ecore/epackage/add", {"name": "P"})
    assert out == {"id": "p1"}

    call_args = mock_client.request.call_args
    assert call_args[1]["headers"]["Authorization"] == "Bearer USERJWT"
    await client.aclose()


@pytest.mark.asyncio
async def test_error_returns_structured_envelope():
    error_resp = _mock_response({"message": "nope"}, 404)
    mock_client = AsyncMock()
    mock_client.request.side_effect = httpx.HTTPStatusError(
        "Not Found", request=MagicMock(), response=error_resp
    )

    with patch("httpx.AsyncClient", return_value=mock_client):
        client = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await client.get("/x")
    assert out["success"] is False
    assert out["error"] == "nope"
    await client.aclose()


@pytest.mark.asyncio
async def test_contract_version_header():
    resp = _mock_response({"status": "ok"})
    mock_client = AsyncMock()
    mock_client.request.return_value = resp

    with patch("httpx.AsyncClient", return_value=mock_client):
        client = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    await client.get("/health")
    call_args = mock_client.request.call_args
    assert "X-Contract-Version" in call_args[1]["headers"]
    await client.aclose()


@pytest.mark.asyncio
async def test_network_error_returns_structured_error():
    mock_client = AsyncMock()
    mock_client.request.side_effect = httpx.ConnectError("Connection refused")

    with patch("httpx.AsyncClient", return_value=mock_client):
        client = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    out = await client.get("/x")
    assert out["success"] is False
    assert "Connection refused" in out["error"]
    await client.aclose()
