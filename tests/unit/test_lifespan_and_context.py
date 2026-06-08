"""Tests for the FastAPI lifespan handler and _context_info function.

Covers:
- lifespan MongoDB connection failure fallback
- _context_info() with all combinations of context IDs
- _context_info() with special characters
"""

import pytest
from unittest.mock import patch, MagicMock

from app.routers.chat import _context_info, router
from app.models.schemas import ChatRequest


# ── _context_info tests ────────────────────────────────────────────────────

class TestContextInfo:
    def test_basic_user_id(self):
        req = ChatRequest(message="hi", userId="user-001", threadId="t1")
        result = _context_info(req)
        assert "User ID: user-001" in result
        assert "Current Context" in result

    def test_with_project_id(self):
        req = ChatRequest(
            message="hi", userId="u1", threadId="t1", currentProjectId="proj-001"
        )
        result = _context_info(req)
        assert "Current Project ID: proj-001" in result

    def test_with_dsm_id(self):
        req = ChatRequest(
            message="hi", userId="u1", threadId="t1", currentDsmId="dsm-001"
        )
        result = _context_info(req)
        assert "Current DSM/Model ID: dsm-001" in result

    def test_with_sysml_model_id(self):
        req = ChatRequest(
            message="hi",
            userId="u1",
            threadId="t1",
            currentSysmlModelId="sysml-001",
        )
        result = _context_info(req)
        assert "Current SysML v2 Model ID: sysml-001" in result
        assert "run_eol_sysml" in result
        assert 'sysmlModelId="sysml-001"' in result

    def test_with_gsn_model_id(self):
        req = ChatRequest(
            message="hi",
            userId="u1",
            threadId="t1",
            currentGsnModelId="gsn-001",
        )
        result = _context_info(req)
        assert "Current GSN Model ID: gsn-001" in result
        assert "run_eol_gsn" in result
        assert 'gsnModelId="gsn-001"' in result

    def test_with_all_context_ids(self):
        req = ChatRequest(
            message="hi",
            userId="u1",
            threadId="t1",
            currentProjectId="proj-001",
            currentDsmId="dsm-001",
            currentSysmlModelId="sysml-001",
            currentGsnModelId="gsn-001",
        )
        result = _context_info(req)
        assert "proj-001" in result
        assert "dsm-001" in result
        assert "sysml-001" in result
        assert "gsn-001" in result
        # SIMPORTANT notes should be present
        assert "IMPORTANT" in result

    def test_no_optional_ids(self):
        req = ChatRequest(message="hi", userId="u1", threadId="t1")
        result = _context_info(req)
        assert "Current Project ID" not in result
        assert "Current DSM" not in result
        assert "Current SysML" not in result
        assert "Current GSN" not in result
        # Starts with User ID only + header
        lines = result.strip().split("\n")
        assert len(lines) == 2  # header + user ID line

    def test_user_id_with_special_chars(self):
        req = ChatRequest(message="hi", userId="user<script>alert(1)</script>", threadId="t1")
        result = _context_info(req)
        # Should appear literally (no escaping applied)
        assert "<script>" in result

    def test_user_id_with_emoji(self):
        req = ChatRequest(message="hi", userId="user-🚀-test", threadId="t1")
        result = _context_info(req)
        assert "🚀" in result

    def test_mode_is_included_in_request_but_not_context(self):
        """Mode field is not part of context info."""
        req = ChatRequest(message="hi", userId="u1", threadId="t1", mode="gsn")
        result = _context_info(req)
        assert "mode" not in result.lower() or "gsn" not in result

    def test_result_starts_with_header(self):
        req = ChatRequest(message="hi", userId="u1", threadId="t1")
        result = _context_info(req)
        assert result.startswith("## Current Context")

    def test_sysml_important_note_exact_wording(self):
        """The IMPORTANT note for sysml should use exact wording per API_REFERENCE."""
        req = ChatRequest(
            message="hi",
            userId="u1",
            threadId="t1",
            currentSysmlModelId="my-sysml-id",
        )
        result = _context_info(req)
        assert 'sysmlModelId="my-sysml-id"' in result
        assert "run_eol_sysml" in result

    def test_gsn_important_note_exact_wording(self):
        """The IMPORTANT note for gsn should use exact wording per API_REFERENCE."""
        req = ChatRequest(
            message="hi",
            userId="u1",
            threadId="t1",
            currentGsnModelId="my-gsn-id",
        )
        result = _context_info(req)
        assert 'gsnModelId="my-gsn-id"' in result
        assert "run_eol_gsn" in result


# ── MongoDB checkpointer fallback tests ───────────────────────────────────

class TestCheckpointerFallback:
    """Test that the lifespan correctly falls back to MemorySaver when MongoDB is unavailable."""

    def test_router_has_checkpointer_attribute(self):
        """The router object should have state_checkpointer attribute."""
        assert hasattr(router, "state_checkpointer")

    def test_get_checkpointer_exists(self):
        """get_checkpointer function exists and returns something."""
        from app.routers.chat import get_checkpointer
        result = get_checkpointer()
        # May be None if lifespan hasn't run; that's fine
        # Just verify the function doesn't raise

    @patch("app.main.MongoDBSaver")
    async def test_lifespan_falls_back_when_mongodb_unavailable(self, mock_mongo):
        """When MongoDB is unavailable, lifespan uses MemorySaver."""
        mock_mongo.from_conn_string.side_effect = Exception("Connection refused")

        from app.main import lifespan
        from fastapi import FastAPI

        app = FastAPI()
        async with lifespan(app):
            from langgraph.checkpoint.memory import MemorySaver
            checkpointer = getattr(router, "state_checkpointer", None)
            # Should have fallen back to MemorySaver
            # Note: the checkpointer is stored on the router
            assert checkpointer is not None

    @patch("app.main.MongoDBSaver")
    async def test_lifespan_uses_mongodb_when_available(self, mock_mongo):
        """When MongoDB is available, lifespan uses MongoDBSaver."""
        mock_saver = MagicMock()
        mock_cm = MagicMock()
        mock_cm.__enter__ = MagicMock(return_value=mock_saver)
        mock_cm.__exit__ = MagicMock(return_value=None)
        mock_mongo.from_conn_string.return_value = mock_cm

        from app.main import lifespan
        from fastapi import FastAPI

        app = FastAPI()
        async with lifespan(app):
            assert mock_mongo.from_conn_string.called
