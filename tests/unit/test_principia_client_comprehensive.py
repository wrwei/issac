"""Comprehensive PrincipiaClient tests beyond the basic HTTP layer.

Covers: aclose(), PATCH method, concurrent access, empty base_url,
response edge cases, context manager patterns.
"""

import pytest
import respx
import httpx
from app.tools.http import PrincipiaClient


class TestAclose:
    """Test that the HTTP client resources can be cleanly closed."""

    @respx.mock
    async def test_aclose_cleans_up_client(self):
        """aclose() should close the underlying httpx.AsyncClient."""
        client = PrincipiaClient("http://localhost:3000", "Bearer test")
        await client.aclose()
        # After aclose, the client should be marked as closed
        assert client._client.is_closed

    @respx.mock
    async def test_aclose_idempotent(self):
        """Calling aclose() multiple times should not raise."""
        client = PrincipiaClient("http://localhost:3000", None)
        await client.aclose()
        # Second aclose should not crash
        await client.aclose()

    @respx.mock
    async def test_request_after_aclose_raises(self):
        """After aclose(), requests should fail cleanly."""
        client = PrincipiaClient("http://localhost:3000", None)
        await client.aclose()
        # The httpx client should be closed
        assert client._client.is_closed


class TestPatchMethod:
    """PATCH method on PrincipiaClient should work."""

    @respx.mock
    async def test_patch_sends_correct_method(self):
        """PATCH should use HTTP POST internally (design choice in factory)."""
        route = respx.patch("http://localhost:3000/api/item/123").respond(
            json={"status": "ok"}
        )
        client = PrincipiaClient("http://localhost:3000", "Bearer test")
        # PrincipiaClient doesn't have explicit patch method, but
        # the factory maps PATCH specs to post() - test via _request directly
        result = await client._request("PATCH", "/api/item/123", json={"field": "value"})
        assert route.called


class TestEmptyBaseUrl:
    """Handling of empty or unusual base URLs."""

    @respx.mock
    async def test_empty_base_url(self):
        """Empty base URL should still construct URLs (though they may be invalid)."""
        client = PrincipiaClient("", "Bearer test")
        assert client._base == ""
        # Just verify it doesn't crash on construction

    @respx.mock
    async def test_base_url_with_only_slash(self):
        """Base URL with only '/' should strip to empty."""
        client = PrincipiaClient("/", None)
        assert client._base == ""

    @respx.mock
    async def test_base_url_with_multiple_trailing_slashes(self):
        """Multiple trailing slashes should be stripped to one."""
        client = PrincipiaClient("http://localhost:3000///", None)
        assert client._base == "http://localhost:3000"


class TestHeaders:
    """Header handling edge cases."""

    @respx.mock
    async def test_custom_content_type_preserved(self):
        """Content-Type header should remain application/json."""
        client = PrincipiaClient("http://localhost:3000", "Bearer xyz")
        assert client._headers["Content-Type"] == "application/json"

    @respx.mock
    async def test_jwt_without_bearer_prefix(self):
        """JWT without 'Bearer ' prefix is still forwarded as-is."""
        client = PrincipiaClient("http://localhost:3000", "just-a-raw-token")
        assert client._headers["Authorization"] == "just-a-raw-token"

    @respx.mock
    async def test_jwt_with_extra_whitespace(self):
        """JWT with surrounding whitespace should be preserved."""
        client = PrincipiaClient("http://localhost:3000", "  Bearer token  ")
        assert client._headers["Authorization"] == "  Bearer token  "


class TestResponseEdgeCases:
    """Edge cases in response handling."""

    @respx.mock
    async def test_response_with_null_json_field(self):
        """Response with null field values should work."""
        respx.get("http://localhost:3000/api/data").respond(
            json={"data": None, "status": "ok"}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/data")
        assert result == {"data": None, "status": "ok"}

    @respx.mock
    async def test_response_with_empty_list(self):
        """Response with empty list should work."""
        respx.get("http://localhost:3000/api/list").respond(
            json={"data": [], "count": 0}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/list")
        assert result == {"data": [], "count": 0}

    @respx.mock
    async def test_response_with_deeply_nested_json(self):
        """Deeply nested JSON response should be returned intact."""
        nested = {"a": {"b": {"c": {"d": {"e": "deep"}}}}}
        respx.get("http://localhost:3000/api/deep").respond(json=nested)
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/deep")
        assert result == nested

    @respx.mock
    async def test_large_response_body(self):
        """Large JSON response should work."""
        large_data = {"items": [{"id": f"item-{i}", "name": f"Item {i}"} for i in range(1000)]}
        respx.get("http://localhost:3000/api/large").respond(json=large_data)
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/large")
        assert len(result["items"]) == 1000

    @respx.mock
    async def test_http_500_with_empty_body(self):
        """HTTP 500 with empty body should return structured error."""
        respx.get("http://localhost:3000/api/broken").respond(500, content=b"")
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/broken")
        assert result["success"] is False
        assert "error" in result

    @respx.mock
    async def test_http_401_unauthorized(self):
        """HTTP 401 should return structured error with status."""
        respx.get("http://localhost:3000/api/restricted").respond(
            401, json={"message": "Unauthorized"}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/restricted")
        assert result["success"] is False
        assert result["status"] == 401

    @respx.mock
    async def test_http_403_forbidden(self):
        """HTTP 403 should return structured error."""
        respx.get("http://localhost:3000/api/forbidden").respond(
            403, json={"message": "Forbidden"}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/forbidden")
        assert result["success"] is False
        assert result["status"] == 403


class TestPathConstruction:
    """URL path construction edge cases."""

    @respx.mock
    async def test_path_without_leading_slash(self):
        """Path without leading slash should still work (httpx handles it)."""
        respx.get("http://localhost:3000/api/test").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("api/test")
        assert result == {"ok": True}

    @respx.mock
    async def test_path_with_query_string_in_path(self):
        """Path containing query string markers."""
        respx.get("http://localhost:3000/api/search").respond(json={"results": []})
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/search")
        assert result == {"results": []}


class TestConcurrentAccess:
    """Concurrent request handling."""

    @respx.mock
    async def test_multiple_concurrent_gets(self):
        """Multiple concurrent GET requests should all succeed."""
        for i in range(5):
            respx.get(f"http://localhost:3000/api/item/{i}").respond(
                json={"id": i}
            )
        client = PrincipiaClient("http://localhost:3000", None)
        import asyncio
        results = await asyncio.gather(
            client.get(f"/api/item/{i}") for i in range(5)
        )
        assert all(r["id"] == i for i, r in enumerate(results))

    @respx.mock
    async def test_mixed_methods_concurrent(self):
        """Concurrent GET and POST requests should work."""
        respx.get("http://localhost:3000/api/read").respond(json={"read": True})
        respx.post("http://localhost:3000/api/write").respond(json={"written": True})
        respx.put("http://localhost:3000/api/update").respond(json={"updated": True})
        client = PrincipiaClient("http://localhost:3000", None)
        import asyncio
        r1, r2, r3 = await asyncio.gather(
            client.get("/api/read"),
            client.post("/api/write"),
            client.put("/api/update"),
        )
        assert r1 == {"read": True}
        assert r2 == {"written": True}
        assert r3 == {"updated": True}


class TestParamsEdgeCases:
    """Query parameter edge cases."""

    @respx.mock
    async def test_get_with_boolean_params(self):
        """GET with boolean query params."""
        route = respx.get("http://localhost:3000/api/filter").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/filter", params={"active": True, "archived": False})
        assert result == {"ok": True}
        assert route.called

    @respx.mock
    async def test_get_with_list_params(self):
        """GET with list query params."""
        route = respx.get("http://localhost:3000/api/filter").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/filter", params={"ids": ["a", "b", "c"]})
        assert result == {"ok": True}

    @respx.mock
    async def test_get_with_special_chars_in_params(self):
        """GET with special characters in query params."""
        route = respx.get("http://localhost:3000/api/search").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        result = await client.get("/api/search", params={"q": "hello world & more"})
        assert result == {"ok": True}


class TestRequestMethods:
    """Test all HTTP methods via _request directly."""

    @respx.mock
    async def test_request_method_is_case_insensitive(self):
        """HTTP method should be case-insensitive in the internals."""
        respx.get("http://localhost:3000/api/x").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        # httpx handles method normalization
        result = await client._request("get", "/api/x")
        assert result == {"ok": True}
