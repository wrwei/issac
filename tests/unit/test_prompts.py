from app.agent.prompts.select import build_system_prompt
from app.agent.prompts import eol_reference


def test_gsn_mode_includes_eol_reference_and_context():
    p = build_system_prompt("gsn", "## Current Context\nUser ID: u1\nCurrent GSN Model ID: g1")
    assert "g1" in p
    assert len(p) > 0
    # GSN mode should include the GSN-specific EOL reference (not SysML)
    assert "GSN / SACM" in p


def test_unknown_mode_falls_back_to_default():
    assert build_system_prompt("nonsense", "") == build_system_prompt("default", "")


def test_domain_model_includes_sysml_eol():
    p = build_system_prompt("domain-model", "User ID: u1")
    assert "S-Prefix Convention" in p  # from EOL_SYSML_REFERENCE


def test_requirement_includes_sysml_eol():
    p = build_system_prompt("requirement", "User ID: u1")
    assert "S-Prefix Convention" in p


def test_state_machine_includes_sysml_eol():
    p = build_system_prompt("state-machine", "User ID: u1")
    assert "S-Prefix Convention" in p


def test_default_mode_no_eol():
    p = build_system_prompt("default", "User ID: u1")
    assert "S-Prefix Convention" not in p
    assert "GSN / SACM" not in p


def test_eol_sysml_reference_not_empty():
    assert len(eol_reference.EOL_SYSML_REFERENCE) > 500


def test_eol_gsn_reference_not_empty():
    assert len(eol_reference.EOL_GSN_REFERENCE) > 500
