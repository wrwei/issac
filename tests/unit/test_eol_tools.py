import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.eol_tools import make_eol_tools
from app.tools.http import PrincipiaClient


def _mock_client():
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        return PrincipiaClient(base_url="http://node", jwt="Bearer t"), mock_client


@pytest.mark.asyncio
async def test_run_eol_sysml_posts_to_ai_eol():
    client, mock_http = _mock_client()
    mock_resp = MagicMock()
    mock_resp.content = b'{"output":"3"}'
    mock_resp.json.return_value = {"output": "3"}
    mock_resp.status_code = 200
    mock_http.request.return_value = mock_resp

    sysml, gsn = make_eol_tools(client)
    out = await sysml.ainvoke({"eolScript": "Part.all.size();", "sysmlModelId": "m1"})
    assert out["output"] == "3"

    call = mock_http.request.call_args
    body = call[1]["json"]
    assert body["language"] == "eol"
    assert "sysmlModelId" in body and body["sysmlModelId"] == "m1"
    await client.aclose()


@pytest.mark.asyncio
async def test_run_eol_gsn_posts_to_ai_eol():
    client, mock_http = _mock_client()
    mock_resp = MagicMock()
    mock_resp.content = b'{"output":"2"}'
    mock_resp.json.return_value = {"output": "2"}
    mock_resp.status_code = 200
    mock_http.request.return_value = mock_resp

    sysml, gsn = make_eol_tools(client)
    out = await gsn.ainvoke({"eolScript": "Goal.all.size();", "gsnModelId": "g1"})
    assert out["output"] == "2"

    call = mock_http.request.call_args
    body = call[1]["json"]
    assert body["language"] == "eol"
    assert body["gsnModelId"] == "g1"
    await client.aclose()
