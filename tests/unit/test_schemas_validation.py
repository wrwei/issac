"""Comprehensive schema validation tests.

Covers all Pydantic models: ChatRequest, ChatResponse, ToolResult, and
a representative subset of the 40+ tool argument models in specs.py.

Tests boundary values, missing required fields, type coercion, and
field constraints.
"""

import pytest
from pydantic import ValidationError

from app.models.schemas import ChatRequest, ChatResponse, ToolResult


# ═══════════════════════════════════════════════════════════════════════
# ChatRequest
# ═══════════════════════════════════════════════════════════════════════


class TestChatRequest:
    def test_minimal_valid(self):
        req = ChatRequest(message="hi", userId="u1", threadId="t1")
        assert req.message == "hi"
        assert req.userId == "u1"
        assert req.threadId == "t1"
        assert req.mode == "default"
        assert req.conversationHistory == []
        assert req.currentProjectId is None

    def test_missing_message_raises(self):
        with pytest.raises(ValidationError) as exc:
            ChatRequest(userId="u1", threadId="t1")
        assert "message" in str(exc.value)

    def test_missing_userId_raises(self):
        with pytest.raises(ValidationError) as exc:
            ChatRequest(message="hi", threadId="t1")
        assert "userId" in str(exc.value)

    def test_missing_threadId_raises(self):
        with pytest.raises(ValidationError) as exc:
            ChatRequest(message="hi", userId="u1")
        assert "threadId" in str(exc.value)

    def test_empty_message_is_valid(self):
        """Empty message is technically valid (LLM will handle it)."""
        req = ChatRequest(message="", userId="u1", threadId="t1")
        assert req.message == ""

    def test_very_long_message(self):
        msg = "x" * 100_000
        req = ChatRequest(message=msg, userId="u1", threadId="t1")
        assert len(req.message) == 100_000

    def test_all_context_fields(self):
        req = ChatRequest(
            message="test",
            userId="u1",
            threadId="t1",
            mode="gsn",
            conversationHistory=[{"role": "user", "content": "prev"}],
            currentProjectId="proj-001",
            currentDsmId="dsm-001",
            currentSysmlModelId="sysml-001",
            currentGsnModelId="gsn-001",
        )
        assert req.currentProjectId == "proj-001"
        assert req.currentDsmId == "dsm-001"
        assert req.currentSysmlModelId == "sysml-001"
        assert req.currentGsnModelId == "gsn-001"
        assert len(req.conversationHistory) == 1

    def test_conversation_history_defaults_to_empty_list(self):
        req = ChatRequest(message="hi", userId="u1", threadId="t1")
        assert req.conversationHistory == []

    def test_mode_any_string_accepted(self):
        """Mode is a plain str — any value is accepted (no Literal constraint)."""
        req = ChatRequest(message="hi", userId="u1", threadId="t1", mode="bogus")
        assert req.mode == "bogus"

    def test_extra_fields_ignored(self):
        """Pydantic ignores extra fields by default."""
        req = ChatRequest(message="hi", userId="u1", threadId="t1", unknown="xyz")  # type: ignore
        assert req.message == "hi"


# ═══════════════════════════════════════════════════════════════════════
# ChatResponse
# ═══════════════════════════════════════════════════════════════════════


class TestChatResponse:
    def test_minimal_valid(self):
        resp = ChatResponse(message="ok", threadId="t1")
        assert resp.message == "ok"
        assert resp.threadId == "t1"
        assert resp.toolResults == []
        assert resp.usage == {}

    def test_with_tool_results(self):
        tr = ToolResult(toolName="echo", toolInput={"x": "y"}, toolResult={"y": "z"})
        resp = ChatResponse(message="ok", threadId="t1", toolResults=[tr])
        assert len(resp.toolResults) == 1
        assert resp.toolResults[0].toolName == "echo"

    def test_with_usage(self):
        resp = ChatResponse(
            message="ok", threadId="t1", usage={"prompt_tokens": 100, "completion_tokens": 50}
        )
        assert resp.usage["prompt_tokens"] == 100

    def test_empty_message_is_valid(self):
        resp = ChatResponse(message="", threadId="t1")
        assert resp.message == ""

    def test_model_dump_roundtrip(self):
        resp = ChatResponse(message="test", threadId="t1")
        d = resp.model_dump()
        assert d["message"] == "test"
        assert d["threadId"] == "t1"


# ═══════════════════════════════════════════════════════════════════════
# ToolResult
# ═══════════════════════════════════════════════════════════════════════


class TestToolResult:
    def test_minimal_valid(self):
        tr = ToolResult(toolName="test", toolInput={}, toolResult=None)
        assert tr.toolName == "test"

    def test_complex_tool_result(self):
        tr = ToolResult(
            toolName="create_project",
            toolInput={"name": "X", "userId": "u1"},
            toolResult={"ActionType": "OK", "data": {"_id": "p1", "name": "X"}},
        )
        d = tr.model_dump()
        assert d["toolResult"]["data"]["_id"] == "p1"

    def test_tool_result_with_string(self):
        tr = ToolResult(toolName="echo", toolInput={}, toolResult="plain string")
        assert tr.toolResult == "plain string"


# ═══════════════════════════════════════════════════════════════════════
# Tool Arg Models (representative sample from specs.py)
# ═══════════════════════════════════════════════════════════════════════


class TestCreateFmeaArgs:
    def test_minimal_valid(self):
        from app.tools.specs import CreateFmeaArgs
        a = CreateFmeaArgs(name="Test FMEA")
        assert a.name == "Test FMEA"
        assert a.analysisKind == "FMEA"
        assert a.ratingScheme is None

    def test_with_all_fields(self):
        from app.tools.specs import CreateFmeaArgs
        a = CreateFmeaArgs(
            name="Full FMEA",
            description="desc",
            analysisKind="FMEDA",
            subjectElement="elem-1",
            linkedSysmlModel="model-1",
            ratingScheme={"min": 1, "max": 5},
        )
        assert a.analysisKind == "FMEDA"
        assert a.ratingScheme["min"] == 1


class TestCreateFmeaRowArgs:
    def test_minimal_valid(self):
        from app.tools.specs import CreateFmeaRowArgs
        a = CreateFmeaRowArgs(fmeaModel="fmea-1", rowOrder=1)
        assert a.rowOrder == 1

    def test_all_fields(self):
        from app.tools.specs import CreateFmeaRowArgs
        a = CreateFmeaRowArgs(
            fmeaModel="fmea-1",
            rowOrder=1,
            itemLabel="Pump",
            failureMode="Stall",
            severity=8.0,
            occurrence=3.0,
            detection=5.0,
        )
        assert a.severity == 8.0
        assert a.failureMode == "Stall"


class TestUpdateFmeaArgs:
    def test_patch_field_accepts_dict(self):
        from app.tools.specs import UpdateFmeaArgs
        a = UpdateFmeaArgs(id="fmea-1", patch={"name": "Renamed"})
        assert a.patch["name"] == "Renamed"


class TestBulkCreateFmeaRowsArgs:
    def test_rows_array(self):
        from app.tools.specs import BulkCreateFmeaRowsArgs
        a = BulkCreateFmeaRowsArgs(fmeaModel="fmea-1", rows=[{"itemLabel": "A"}, {"itemLabel": "B"}])
        assert len(a.rows) == 2


class TestAddTraceArgs:
    def test_minimal_valid(self):
        from app.tools.specs import AddTraceArgs
        a = AddTraceArgs(source="s1", targets=["t1", "t2"], projectID="proj-1")
        assert a.projectID == "proj-1"
        assert len(a.targets) == 2


class TestListComponentProfilesArgs:
    def test_project_id(self):
        from app.tools.specs import ListComponentProfilesArgs
        a = ListComponentProfilesArgs(projectId="proj-1")
        assert a.projectId == "proj-1"


class TestStartFmeaReviewArgs:
    def test_fmea_id(self):
        from app.tools.specs import StartFmeaReviewArgs
        a = StartFmeaReviewArgs(fmeaId="fmea-1")
        assert a.fmeaId == "fmea-1"


class TestEolArgs:
    def test_eol_sysml(self):
        from app.tools.eol_tools import EolSysmlArgs
        a = EolSysmlArgs(eolScript="Part.all.size();", sysmlModelId="m1")
        assert a.eolScript == "Part.all.size();"

    def test_eol_gsn(self):
        from app.tools.eol_tools import EolGsnArgs
        a = EolGsnArgs(eolScript="Goal.all.size();", gsnModelId="g1")
        assert a.eolScript == "Goal.all.size();"


class TestResolveElementsArgs:
    def test_ids_array(self):
        from app.tools.specs import ResolveElementsArgs
        a = ResolveElementsArgs(ids=["id1", "id2", "id3"])
        assert len(a.ids) == 3


class TestHandoffArgs:
    def test_default_rationale_empty(self):
        from app.agent.specialists import HandoffArgs
        a = HandoffArgs()
        assert a.rationale == ""
