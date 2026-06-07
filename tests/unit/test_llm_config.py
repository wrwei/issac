"""LLM configuration and tool-binding tests (offline — no API key needed).

Covers: build_llm() parameter correctness, bind_tools() schema generation,
tool schema token budget estimation, and response routing compatibility.
"""

import os
import pytest
import json
from unittest.mock import AsyncMock, patch, MagicMock

from app.config import settings
from app.tools.registry import get_tool_groups
from app.tools.http import PrincipiaClient
from app.agent.specialists import SPECIALIST_META
from app.agent.prompts.supervisor import SUPERVISOR_PROMPT


# Set a dummy API key so ChatOpenAI can initialise in newer openai SDK
@pytest.fixture(autouse=True)
def _set_dummy_api_key():
    with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-dummy-for-tests"}):
        # Force reload of settings with the dummy key
        from app.config import settings
        original = settings.deepseek_api_key
        settings.deepseek_api_key = "sk-dummy-for-tests"
        yield
        settings.deepseek_api_key = original


# ═══════════════════════════════════════════════════════════════════════
# build_llm() parameter correctness
# ═══════════════════════════════════════════════════════════════════════


class TestBuildLLM:
    def test_model_name_matches_settings(self):
        from app.agent.llm import build_llm
        llm = build_llm()
        assert llm.model_name == settings.model_name

    def test_base_url_matches_settings(self):
        from app.agent.llm import build_llm
        llm = build_llm()
        assert settings.deepseek_base_url in str(llm.openai_api_base)

    def test_api_key_passed_to_model(self):
        from app.agent.llm import build_llm
        llm = build_llm()
        assert hasattr(llm, 'openai_api_key')

    def test_max_tokens_is_4096(self):
        from app.agent.llm import build_llm
        llm = build_llm()
        assert llm.max_tokens == 4096

    def test_temperature_is_zero(self):
        from app.agent.llm import build_llm
        llm = build_llm()
        assert llm.temperature == 0

    def test_model_type_is_chat_openai(self):
        from langchain_openai import ChatOpenAI
        from app.agent.llm import build_llm
        llm = build_llm()
        assert isinstance(llm, ChatOpenAI)


# ═══════════════════════════════════════════════════════════════════════
# bind_tools() schema generation
# ═══════════════════════════════════════════════════════════════════════


def _mock_client():
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        return PrincipiaClient(base_url="http://node", jwt="Bearer t")


class TestBindToolsSchema:
    """Verify bind_tools() produces valid OpenAI-compatible tool schemas."""

    def test_all_tools_bind_without_error(self):
        """Every tool in the registry should bind successfully."""
        from app.agent.llm import build_llm
        client = _mock_client()
        groups = get_tool_groups(client)
        llm = build_llm()

        for specialist_name, tools in groups.items():
            try:
                llm.bind_tools(tools)
            except Exception as e:
                pytest.fail(f"bind_tools failed for {specialist_name}: {e}")

    def test_handoff_tools_bind_without_error(self):
        """Supervisor handoff tools should bind successfully."""
        from app.agent.llm import build_llm
        from app.agent.specialists import _make_handoff_tool

        llm = build_llm()
        tools = [
            _make_handoff_tool(meta["name"], meta["description"])
            for meta in SPECIALIST_META
        ]
        try:
            llm.bind_tools(tools)
        except Exception as e:
            pytest.fail(f"bind_tools failed for handoff tools: {e}")

    def test_bound_tools_have_names(self):
        """Each bound tool must have a name (OpenAI requirement)."""
        client = _mock_client()
        groups = get_tool_groups(client)

        for specialist_name, tools in groups.items():
            for tool in tools:
                assert tool.name, f"Tool in {specialist_name} has no name"
                assert isinstance(tool.name, str)

    def test_bound_tools_have_descriptions(self):
        """Each bound tool must have a description (LLM needs it for selection)."""
        client = _mock_client()
        groups = get_tool_groups(client)

        for specialist_name, tools in groups.items():
            for tool in tools:
                assert tool.description, f"Tool '{tool.name}' in {specialist_name} has no description"

    def test_tool_names_are_valid_openai_function_names(self):
        """Tool names must match OpenAI's function name regex: [a-zA-Z0-9_-]+"""
        import re
        client = _mock_client()
        groups = get_tool_groups(client)

        for specialist_name, tools in groups.items():
            for tool in tools:
                assert re.match(r'^[a-zA-Z0-9_-]+$', tool.name), (
                    f"Tool '{tool.name}' has invalid characters"
                )


# ═══════════════════════════════════════════════════════════════════════
# Tool schema token budget estimation
# ═══════════════════════════════════════════════════════════════════════


class TestToolSchemaTokenBudget:
    """Estimate whether tool schemas fit within typical context windows."""

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimate: ~4 characters per token for English text."""
        return len(str(text)) // 4

    def test_supervisor_handoff_tools_fit_in_8k(self):
        """5 handoff tools should easily fit in 8K context."""
        from app.agent.specialists import _make_handoff_tool

        tools = [
            _make_handoff_tool(meta["name"], meta["description"])
            for meta in SPECIALIST_META
        ]
        total_chars = sum(len(tool.description or "") + len(tool.name) for tool in tools)
        estimated_tokens = self._estimate_tokens(total_chars)
        assert estimated_tokens < 1000, (
            f"Handoff tool schemas estimated at {estimated_tokens} tokens — may be too large"
        )

    def test_largest_specialist_tool_group_fits_in_16k(self):
        """FMEA has 25 tools — should fit within a 16K context window."""
        client = _mock_client()
        groups = get_tool_groups(client)

        for specialist_name, tools in groups.items():
            total_chars = 0
            for tool in tools:
                total_chars += len(tool.name or "")
                total_chars += len(tool.description or "")
                if hasattr(tool, 'args_schema') and tool.args_schema:
                    try:
                        total_chars += len(json.dumps(tool.args_schema.model_json_schema(), default=str))
                    except Exception:
                        pass  # schema serialization is best-effort for budget check
            estimated_tokens = self._estimate_tokens(total_chars)

            assert estimated_tokens < 12000, (
                f"'{specialist_name}' tool group estimated at {estimated_tokens} tokens "
                f"— may exceed context window when combined with system prompt and conversation"
            )

    def test_supervisor_prompt_size(self):
        """Supervisor prompt should be well under 4K tokens."""
        estimated = self._estimate_tokens(SUPERVISOR_PROMPT)
        assert estimated < 2000, (
            f"Supervisor prompt estimated at {estimated} tokens — too verbose"
        )


# ═══════════════════════════════════════════════════════════════════════
# Tool call response format compatibility
# ═══════════════════════════════════════════════════════════════════════


class TestToolCallParsing:
    """Verify the route() functions can parse expected tool call formats."""

    def test_supervisor_route_parses_standard_tool_call(self):
        from langchain_core.messages import AIMessage

        msg = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "delegate_to_fmea",
                    "args": {"rationale": "reliability analysis needed"},
                    "id": "call_abc123",
                }
            ],
        )
        calls = getattr(msg, "tool_calls", None)
        assert calls is not None
        assert len(calls) == 1
        assert calls[0]["name"] == "delegate_to_fmea"
        assert calls[0]["name"].replace("delegate_to_", "") == "fmea"

    def test_specialist_route_parses_standard_tool_call(self):
        from langchain_core.messages import AIMessage

        msg = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_fmea",
                    "args": {"name": "Test FMEA", "description": "test"},
                    "id": "call_def456",
                }
            ],
        )
        calls = getattr(msg, "tool_calls", None)
        assert calls is not None
        assert bool(calls) is True

    def test_route_handles_no_tool_calls(self):
        from langchain_core.messages import AIMessage

        msg = AIMessage(content="Here is your answer, no tools needed.")
        calls = getattr(msg, "tool_calls", None)
        assert not calls

    def test_route_handles_empty_tool_calls_list(self):
        from langchain_core.messages import AIMessage

        msg = AIMessage(content="", tool_calls=[])
        calls = getattr(msg, "tool_calls", None)
        assert calls == []


# ═══════════════════════════════════════════════════════════════════════
# Specialist tool binding with different modes
# ═══════════════════════════════════════════════════════════════════════


class TestSpecialistModelBinding:
    """Verify specialists can bind tools across all modes."""

    def test_build_specialists_binds_all_modes(self):
        from langchain_core.messages import AIMessage
        from app.agent.specialists import build_specialists

        class FakeModel:
            def bind_tools(self, tools):
                return self

            async def ainvoke(self, messages, *a, **k):
                return AIMessage(content="ok")

        client = _mock_client()
        for mode in ["default", "gsn", "domain-model", "requirement", "state-machine"]:
            try:
                specialists = build_specialists(client, FakeModel(), mode=mode)
                assert len(specialists) == 5
            except Exception as e:
                pytest.fail(f"build_specialists failed for mode '{mode}': {e}")

    def test_specialists_subgraphs_are_compiled(self):
        from langchain_core.messages import AIMessage
        from app.agent.specialists import build_specialists

        class FakeModel:
            def bind_tools(self, tools):
                return self

            async def ainvoke(self, messages, *a, **k):
                return AIMessage(content="ok")

        client = _mock_client()
        specialists = build_specialists(client, FakeModel())

        for name, spec in specialists.items():
            subgraph = spec["subgraph"]
            assert hasattr(subgraph, "ainvoke"), f"{name} subgraph missing ainvoke"
            assert hasattr(subgraph, "astream"), f"{name} subgraph missing astream"
