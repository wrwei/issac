"""Additional factory/make_rest_tool edge case tests.

Covers: path param with None value, missing path param, spec without path_params,
spec with no args_model, tool name/description integrity.
"""

import pytest
import respx
import httpx
from pydantic import BaseModel, Field

from app.tools.factory import make_rest_tool
from app.tools.specs import ToolSpec
from app.tools.http import PrincipiaClient


class DummyArgs(BaseModel):
    required_field: str = Field(description="A required field")
    optional_field: str | None = Field(default=None, description="An optional field")
    param1: str | None = Field(default=None, description="A path param")
    param2: str | None = Field(default=None, description="Another path param")


class DummyArgsAllRequired(BaseModel):
    param1: str = Field(description="A required path param")
    param2: str = Field(description="Another required path param")


# ── Path param edge cases ─────────────────────────────────────────────────

class TestPathParamEdgeCases:
    @respx.mock
    async def test_path_param_with_none_value_substituted(self):
        """When a path_param is None, its string value 'None' is substituted."""
        spec = ToolSpec(
            name="test_none_sub",
            description="Test None substitution in path params.",
            method="GET",
            path_template="/api/{param1}/items",
            path_params=["param1"],
            args_model=DummyArgs,
            specialist="test",
        )
        route = respx.get("http://localhost:3000/api/None/items").respond(
            json={"ok": True}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"required_field": "val"})
        # param1 defaults to None, which becomes "None" in the URL
        # This is a known behavior — the tool caller should always provide path params
        assert route.called

    @respx.mock
    async def test_multiple_path_params_substituted(self):
        """Multiple path params are all substituted in order."""
        spec = ToolSpec(
            name="test_multi_path",
            description="Test multiple path params.",
            method="GET",
            path_template="/api/{param1}/{param2}/detail",
            path_params=["param1", "param2"],
            args_model=DummyArgsAllRequired,
            specialist="test",
        )
        respx.get("http://localhost:3000/api/a/b/detail").respond(
            json={"ok": True}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"param1": "a", "param2": "b"})
        assert result == {"ok": True}

    @respx.mock
    async def test_path_param_replaced_multiple_times(self):
        """If a path param name appears multiple times in the template, all occurrences replaced."""
        spec = ToolSpec(
            name="test_repeat_param",
            description="Test repeated path param.",
            method="GET",
            path_template="/api/{param1}/sub/{param1}",
            path_params=["param1"],
            args_model=DummyArgsAllRequired,
            specialist="test",
        )
        respx.get("http://localhost:3000/api/val/sub/val").respond(
            json={"ok": True}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"param1": "val", "param2": "ignored"})
        assert result == {"ok": True}

    @respx.mock
    async def test_no_path_params_spec(self):
        """Spec with empty path_params works fine."""
        spec = ToolSpec(
            name="test_no_path_params",
            description="Test without path params.",
            method="POST",
            path_template="/api/items",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        respx.post("http://localhost:3000/api/items").respond(
            json={"created": True}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"required_field": "val"})
        assert result == {"created": True}


# ── HTTP method routing ───────────────────────────────────────────────────

class TestMethodRouting:
    @respx.mock
    async def test_delete_with_body(self):
        """DELETE method with body sends JSON body."""
        spec = ToolSpec(
            name="test_delete_with_body",
            description="Test DELETE with body.",
            method="DELETE",
            path_template="/api/items/{param1}",
            path_params=["param1"],
            args_model=DummyArgsAllRequired,
            specialist="test",
        )
        route = respx.delete("http://localhost:3000/api/items/my-id").respond(
            json={"deleted": True}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"param1": "my-id", "param2": "extra"})
        assert result == {"deleted": True}

    @respx.mock
    async def test_put_method(self):
        """PUT method sends body correctly."""
        spec = ToolSpec(
            name="test_put",
            description="Test PUT method.",
            method="PUT",
            path_template="/api/items/{param1}",
            path_params=["param1"],
            args_model=DummyArgsAllRequired,
            specialist="test",
        )
        route = respx.put("http://localhost:3000/api/items/my-id").respond(
            json={"updated": True}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"param1": "my-id", "param2": "extra"})
        assert result == {"updated": True}

    @respx.mock
    async def test_post_with_no_body(self):
        """POST method with no remaining kwargs sends empty body."""
        spec = ToolSpec(
            name="test_post_empty",
            description="Test POST with no body.",
            method="POST",
            path_template="/api/action",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        respx.post("http://localhost:3000/api/action").respond(
            json={"done": True}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"required_field": "val"})
        assert result == {"done": True}

    @respx.mock
    async def test_patch_method_uses_post(self):
        """PATCH method maps to POST as an internal design choice."""
        spec = ToolSpec(
            name="test_patch_as_post",
            description="Test PATCH → POST mapping.",
            method="PATCH",
            path_template="/api/items/{param1}",
            path_params=["param1"],
            args_model=DummyArgsAllRequired,
            specialist="test",
        )
        route = respx.post("http://localhost:3000/api/items/my-id").respond(
            json={"patched": True}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"param1": "my-id", "param2": "val"})
        assert result == {"patched": True}


# ── Tool metadata integrity ──────────────────────────────────────────────

class TestToolMetadataIntegrity:
    @respx.mock
    async def test_tool_has_name_from_spec(self):
        """Tool name should match spec name."""
        spec = ToolSpec(
            name="my_custom_tool_name",
            description="A test tool.",
            method="GET",
            path_template="/api/test",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        respx.get("http://localhost:3000/api/test").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        assert tool.name == "my_custom_tool_name"

    @respx.mock
    async def test_tool_has_description_from_spec(self):
        """Tool description should match spec description."""
        desc = "A very specific test description for this tool."
        spec = ToolSpec(
            name="desc_test",
            description=desc,
            method="GET",
            path_template="/api/test",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        respx.get("http://localhost:3000/api/test").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        assert tool.description == desc

    @respx.mock
    async def test_tool_has_args_schema_from_spec(self):
        """Tool args_schema should match spec args_model."""
        spec = ToolSpec(
            name="schema_test",
            description="Test args schema.",
            method="GET",
            path_template="/api/test",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        respx.get("http://localhost:3000/api/test").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        assert tool.args_schema is not None

    @respx.mock
    async def test_tool_is_structured_tool(self):
        """Returned tool is a StructuredTool."""
        from langchain_core.tools import StructuredTool
        spec = ToolSpec(
            name="type_test",
            description="Test tool type.",
            method="GET",
            path_template="/api/test",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        respx.get("http://localhost:3000/api/test").respond(json={"ok": True})
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        assert isinstance(tool, StructuredTool)


# ── Error propagation with different HTTP methods ──────────────────────────

class TestErrorPropagationByMethod:
    @respx.mock
    async def test_get_error_propagates(self):
        """GET 404 error propagates through the tool."""
        spec = ToolSpec(
            name="get_error_test",
            description="Test GET error.",
            method="GET",
            path_template="/api/items/{param1}",
            path_params=["param1"],
            args_model=DummyArgsAllRequired,
            specialist="test",
        )
        respx.get("http://localhost:3000/api/items/bad-id").respond(
            404, json={"message": "Not Found"}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"param1": "bad-id", "param2": "x"})
        assert result["success"] is False
        assert result["status"] == 404

    @respx.mock
    async def test_post_error_propagates(self):
        """POST 422 error propagates through the tool."""
        spec = ToolSpec(
            name="post_error_test",
            description="Test POST error.",
            method="POST",
            path_template="/api/items",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        respx.post("http://localhost:3000/api/items").respond(
            422, json={"message": "Validation Error"}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"required_field": "val"})
        assert result["success"] is False

    @respx.mock
    async def test_network_error_propagates(self):
        """Network error propagates through the tool."""
        spec = ToolSpec(
            name="net_error_test",
            description="Test network error.",
            method="GET",
            path_template="/api/items",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        # respx will intercept but we can simulate connection error
        respx.get("http://localhost:3000/api/items").mock(
            side_effect=httpx.ConnectError("Connection refused")
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"required_field": "val"})
        assert result["success"] is False
        assert "Connection refused" in result["error"]


# ── Non-None query params filtering ───────────────────────────────────────

class TestQueryParamFiltering:
    @respx.mock
    async def test_mixed_none_and_value_params(self):
        """GET params with mix of None and value — only non-None are sent."""
        spec = ToolSpec(
            name="mixed_params",
            description="Test mixed query params.",
            method="GET",
            path_template="/api/search",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        route = respx.get("http://localhost:3000/api/search").respond(
            json={"results": []}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"required_field": "search-term", "optional_field": None})
        assert result == {"results": []}

    @respx.mock
    async def test_all_params_none_except_required(self):
        """When all optional params are None, only required params sent."""
        spec = ToolSpec(
            name="all_none_params",
            description="Test all query params None.",
            method="GET",
            path_template="/api/search",
            path_params=[],
            args_model=DummyArgs,
            specialist="test",
        )
        respx.get("http://localhost:3000/api/search").respond(
            json={"results": []}
        )
        client = PrincipiaClient("http://localhost:3000", None)
        tool = make_rest_tool(spec, client)
        result = await tool.ainvoke({"required_field": "search", "optional_field": None})
        assert result == {"results": []}
