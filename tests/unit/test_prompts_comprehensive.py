"""Comprehensive prompt tests beyond what test_prompts.py covers.

Tests: FMEA prompt, traceability prompt, supervisor prompt content,
prompt composition flow for all specialists, edge cases.
"""

import pytest
from app.agent.prompts.select import build_system_prompt
from app.agent.prompts.supervisor import SUPERVISOR_PROMPT
from app.agent.prompts import fmea as fmea_prompt
from app.agent.prompts import traceability as traceability_prompt
from app.agent.prompts.default import PROMPT as DEFAULT_PROMPT
from app.agent.prompts.domain_model import PROMPT as DOMAIN_MODEL_PROMPT
from app.agent.prompts.requirement import PROMPT as REQUIREMENT_PROMPT
from app.agent.prompts.state_machine import PROMPT as STATE_MACHINE_PROMPT
from app.agent.prompts.eol_reference import EOL_SYSML_REFERENCE, EOL_GSN_REFERENCE


# ── Prompt sanity checks ──────────────────────────────────────────────────

class TestAllPromptsExist:
    """Verify all prompt constants exist and are non-empty strings."""

    def test_default_prompt_exists(self):
        assert isinstance(DEFAULT_PROMPT, str)
        assert len(DEFAULT_PROMPT) > 100

    def test_domain_model_prompt_exists(self):
        assert isinstance(DOMAIN_MODEL_PROMPT, str)
        assert len(DOMAIN_MODEL_PROMPT) > 100

    def test_requirement_prompt_exists(self):
        assert isinstance(REQUIREMENT_PROMPT, str)
        assert len(REQUIREMENT_PROMPT) > 100

    def test_state_machine_prompt_exists(self):
        assert isinstance(STATE_MACHINE_PROMPT, str)
        assert len(STATE_MACHINE_PROMPT) > 100

    def test_fmea_prompt_exists(self):
        assert isinstance(fmea_prompt.PROMPT, str)
        assert len(fmea_prompt.PROMPT) > 100

    def test_traceability_prompt_exists(self):
        assert isinstance(traceability_prompt.PROMPT, str)
        assert len(traceability_prompt.PROMPT) > 100

    def test_supervisor_prompt_exists(self):
        assert isinstance(SUPERVISOR_PROMPT, str)
        assert len(SUPERVISOR_PROMPT) > 100


class TestFmeaPromptContent:
    """Verify FMEA specialist prompt contains expected domain terms."""

    def test_fmea_prompt_mentions_fmea(self):
        assert "FMEA" in fmea_prompt.PROMPT

    def test_fmea_prompt_references_tools(self):
        """FMEA prompt should instruct the model to use tools."""
        lower = fmea_prompt.PROMPT.lower()
        assert "tool" in lower or "function" in lower


class TestTraceabilityPromptContent:
    """Verify traceability specialist prompt contains expected terms."""

    def test_traceability_prompt_mentions_traceability(self):
        lower = traceability_prompt.PROMPT.lower()
        assert "trace" in lower or "link" in lower


class TestSupervisorPromptContent:
    """Verify supervisor prompt has expected routing instructions."""

    def test_supervisor_prompt_mentions_delegation(self):
        """Supervisor should mention delegation or handoff concept."""
        lower = SUPERVISOR_PROMPT.lower()
        assert "delegat" in lower or "handoff" in lower or "specialist" in lower

    def test_supervisor_prompt_no_eol_reference(self):
        """Supervisor should not include EOL reference (handled by specialists)."""
        assert "S-Prefix Convention" not in SUPERVISOR_PROMPT

    def test_supervisor_prompt_is_long_enough(self):
        """Supervisor prompt should be substantial."""
        assert len(SUPERVISOR_PROMPT) > 200


# ── build_system_prompt comprehensive ───────────────────────────────────

class TestBuildSystemPromptModes:
    """Test all mode strings with build_system_prompt."""

    CONTEXT = "Test context info"

    def test_default_mode_includes_context(self):
        result = build_system_prompt("default", self.CONTEXT)
        assert self.CONTEXT in result

    def test_domain_model_mode_includes_context(self):
        result = build_system_prompt("domain-model", self.CONTEXT)
        assert self.CONTEXT in result

    def test_requirement_mode_includes_context(self):
        result = build_system_prompt("requirement", self.CONTEXT)
        assert self.CONTEXT in result

    def test_state_machine_mode_includes_context(self):
        result = build_system_prompt("state-machine", self.CONTEXT)
        assert self.CONTEXT in result

    def test_gsn_mode_includes_context(self):
        result = build_system_prompt("gsn", self.CONTEXT)
        assert self.CONTEXT in result

    def test_empty_context_is_handled(self):
        """Empty context string should not break prompt."""
        result = build_system_prompt("default", "")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_context_with_special_chars(self):
        """Context with markdown and special chars should be included."""
        ctx = "## Header\n- Item 1\n- Item 2\n`code`"
        result = build_system_prompt("default", ctx)
        assert "Item 1" in result

    def test_context_with_unicode(self):
        ctx = "Context: システム工学 / Système"
        result = build_system_prompt("default", ctx)
        assert "システム工学" in result

    def test_all_modes_return_strings(self):
        """Every mode returns a non-empty string."""
        modes = ["default", "domain-model", "requirement", "state-machine", "gsn"]
        for mode in modes:
            result = build_system_prompt(mode, "ctx")
            assert isinstance(result, str)
            assert len(result) > 50, f"Mode '{mode}' returned too-short prompt"

    def test_same_mode_same_context_returns_same_prompt(self):
        """build_system_prompt is deterministic."""
        r1 = build_system_prompt("default", "ctx")
        r2 = build_system_prompt("default", "ctx")
        assert r1 == r2


# ── EOL reference content ─────────────────────────────────────────────────

class TestEolReferenceContent:
    def test_sysml_reference_has_key_sections(self):
        """EOL SysML reference should document key features."""
        ref = EOL_SYSML_REFERENCE
        # Check for presence of SysML-related content
        assert "Part" in ref or "S-" in ref or "SysML" in ref

    def test_gsn_reference_has_key_sections(self):
        """EOL GSN reference should document key features."""
        ref = EOL_GSN_REFERENCE
        assert "GSN" in ref or "Goal" in ref or "SACM" in ref

    def test_eol_references_distinct(self):
        """SysML and GSN EOL references should differ."""
        assert EOL_SYSML_REFERENCE != EOL_GSN_REFERENCE


# ── Mode-specific prompt content ──────────────────────────────────────────

class TestModeSpecificContent:
    def test_sysml_modes_include_eol_reference(self):
        """Domain model, requirement, state machine modes include EOL SysML reference."""
        for mode in ("domain-model", "requirement", "state-machine"):
            result = build_system_prompt(mode, "ctx")
            assert "S-Prefix Convention" in result, f"Mode '{mode}' missing SysML EOL ref"

    def test_gsn_mode_includes_gsn_eol_reference(self):
        """GSN mode includes GSN/SACM EOL reference."""
        result = build_system_prompt("gsn", "ctx")
        assert "GSN / SACM" in result

    def test_default_mode_no_eol(self):
        """Default mode has no EOL reference."""
        result = build_system_prompt("default", "ctx")
        assert "S-Prefix Convention" not in result
        assert "GSN / SACM" not in result

    def test_domain_model_prompt_distinct_from_default(self):
        """Domain model prompt differs from default prompt."""
        r_default = build_system_prompt("default", "ctx")
        r_dm = build_system_prompt("domain-model", "ctx")
        assert r_default != r_dm

    def test_requirement_prompt_distinct_from_domain_model(self):
        """Each mode has distinct prompt content."""
        r_req = build_system_prompt("requirement", "ctx")
        r_dm = build_system_prompt("domain-model", "ctx")
        assert r_req != r_dm
