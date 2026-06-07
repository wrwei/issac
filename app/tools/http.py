from contextlib import asynccontextmanager
import httpx
from app.config import settings


class PrincipiaClient:
    def __init__(self, base_url: str, jwt: str | None):
        self._base = base_url.rstrip("/")
        self._headers = {
            "Content-Type": "application/json",
            "X-Contract-Version": settings.contract_version,
        }
        if jwt:
            self._headers["Authorization"] = jwt
        self._client = httpx.AsyncClient(timeout=120)

    async def _request(self, method: str, path: str, json=None, params=None):
        url = f"{self._base}{path}"
        try:
            r = await self._client.request(
                method, url, json=json, params=params, headers=self._headers
            )
            r.raise_for_status()
            return r.json() if r.content else {}
        except httpx.HTTPStatusError as e:
            body = e.response.json() if e.response.content else {}
            return {
                "error": body.get("message") or str(e),
                "status": e.response.status_code,
                "success": False,
            }
        except httpx.HTTPError as e:
            return {"error": str(e), "success": False}

    async def get(self, path, params=None):
        return await self._request("GET", path, params=params)

    async def post(self, path, json=None):
        return await self._request("POST", path, json=json)

    async def put(self, path, json=None):
        return await self._request("PUT", path, json=json)

    async def delete(self, path, json=None):
        return await self._request("DELETE", path, json=json)

    async def aclose(self):
        await self._client.aclose()
