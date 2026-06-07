"""Specialists registry tests.

Covers build_specialists(), HandoffArgs, _make_handoff_tool, _compose_specialist_prompt,
and SPECIALIST_META integrity.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.http import PrincipiaClient
from app.agent.specialists import (
    build_specialists,
    HandoffArgs,
    _make_handoff_tool,
    SPECIALIST_META,
)


def _client():
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        return PrincipiaClient(base_url="http://node", jwt="Bearer t")


class FakeModel:
    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages, *a, **k):
        from langchain_core.messages import AIMessage
        return AIMessage(content="ok")


# ── build_specialists ─────────────────────────────────────────────────


def test_build_specialists_returns_all_five():
    specialists = build_specialists(_client(), FakeModel(), mode="default")
    assert set(specialists.keys()) == {"projects", "fmea", "traceability", "sysml", "gsn"}


def test_build_specialists_each_has_required_keys():
    specialists = build_specialists(_client(), FakeModel(), mode="default")
    for name, spec in specialists.items():
        assert "name" in spec
        assert "subgraph" in spec
        assert "handoff_tool" in spec
        assert "tools" in spec
        assert spec["name"] == name


def test_build_specialists_subgraph_is_compiled():
    specialists = build_specialists(_client(), FakeModel(), mode="default")
    for spec in specialists.values():
        # Compiled graphs have .ainvoke
        assert hasattr(spec["subgraph"], "ainvoke")


def test_build_specialists_handoff_tools_named_correctly():
    specialists = build_specialists(_client(), FakeModel(), mode="default")
    expected = {
        "projects": "delegate_to_projects",
        "fmea": "delegate_to_fmea",
        "traceability": "delegate_to_traceability",
        "sysml": "delegate_to_sysml",
        "gsn": "delegate_to_gsn",
    }
    for name, spec in specialists.items():
        assert spec["handoff_tool"].name == expected[name]


def test_build_specialists_tool_counts():
    specialists = build_specialists(_client(), FakeModel(), mode="default")
    assert len(specialists["projects"]["tools"]) == 3
    assert len(specialists["fmea"]["tools"]) == 25
    assert len(specialists["traceability"]["tools"]) == 13
    assert len(specialists["sysml"]["tools"]) == 1
    assert len(specialists["gsn"]["tools"]) == 1


def test_build_specialists_mode_gsn():
    """GSN mode doesn't break build_specialists."""
    specialists = build_specialists(_client(), FakeModel(), mode="gsn")
    assert set(specialists.keys()) == {"projects", "fmea", "traceability", "sysml", "gsn"}


def test_build_specialists_mode_domain_model():
    specialists = build_specialists(_client(), FakeModel(), mode="domain-model")
    assert set(specialists.keys()) == {"projects", "fmea", "traceability", "sysml", "gsn"}


# ── HandoffArgs ───────────────────────────────────────────────────────


def test_handoff_args_default():
    a = HandoffArgs()
    assert a.rationale == ""


def test_handoff_args_with_rationale():
    a = HandoffArgs(rationale="user asked for reliability analysis")
    assert a.rationale == "user asked for reliability analysis"


# ── _make_handoff_tool ────────────────────────────────────────────────


def test_make_handoff_tool_returns_structured_tool():
    from langchain_core.tools import StructuredTool
    tool = _make_handoff_tool("test", "Test description")
    assert isinstance(tool, StructuredTool)
    assert tool.name == "delegate_to_test"
    assert tool.description == "Test description"


@pytest.mark.asyncio
async def test_handoff_tool_emits_command():
    """The handoff tool returns a Command(goto=name)."""
    tool = _make_handoff_tool("fmea", "Routes to FMEA")
    result = await tool.ainvoke({"rationale": "testing"})
    from langgraph.types import Command
    assert isinstance(result, Command)
    assert result.goto == "fmea"


# ── SPECIALIST_META integrity ────────────────────────────────────────


def test_specialist_meta_has_five_entries():
    assert len(SPECIALIST_META) == 5


def test_specialist_meta_names_unique():
    names = [m["name"] for m in SPECIALIST_META]
    assert len(names) == len(set(names))


def test_specialist_meta_all_have_required_fields():
    required = {"name", "description", "prompt_key", "tool_group"}
    for meta in SPECIALIST_META:
        assert required.issubset(meta.keys())


def test_specialist_meta_tool_groups_match_registry():
    """SPECIALIST_META tool_group values must match get_tool_groups keys."""
    from app.tools.registry import get_tool_groups
    groups = get_tool_groups(_client())
    for meta in SPECIALIST_META:
        assert meta["tool_group"] in groups, (
            f"{meta['tool_group']} not in tool groups {list(groups.keys())}"
        )


# ── FMEA specialist uses fmea prompt (not mode-based) ────────────────


def test_fmea_specialist_uses_dedicated_prompt():
    """FMEA specialist has prompt_key=None — uses fmea prompt directly."""
    fmea_meta = next(m for m in SPECIALIST_META if m["name"] == "fmea")
    assert fmea_meta["prompt_key"] is None


def test_traceability_specialist_uses_dedicated_prompt():
    trace_meta = next(m for m in SPECIALIST_META if m["name"] == "traceability")
    assert trace_meta["prompt_key"] is None


# ── SysML specialist uses mode-based prompts ──────────────────────────


def test_sysml_specialist_uses_prompt_key():
    sysml_meta = next(m for m in SPECIALIST_META if m["name"] == "sysml")
    assert sysml_meta["prompt_key"] == "domain-model"
