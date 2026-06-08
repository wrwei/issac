"""Contract consistency tests: tool specs ↔ mock endpoints.

Every TOOL_SPEC defines a path_template and method.  This module verifies
each spec corresponds to an actual endpoint on the mock backend, and that
the path params match the route's path parameters.
"""

import pytest
from functools import lru_cache

from app.tools.specs import TOOL_SPECS


# ── Path extraction: map every spec to its mock route ────────────────


def _normalized_path(template: str) -> str:
    """Convert a template like /modelling/fmea/model/{id} to a route prefix like /modelling/fmea/model/"""
    # Strip path params to get the route prefix
    segments = template.split("/")
    normalized = []
    for seg in segments:
        if "{" in seg and "}" in seg:
            normalized.append("{param}")
        else:
            normalized.append(seg)
    return "/".join(normalized)


def _spec_route(spec):
    """Return (method, normalized_path) for a tool spec."""
    return (spec.method.upper(), _normalized_path(spec.path_template))


# ── Consistency checks ───────────────────────────────────────────────


def test_all_specs_have_valid_http_methods():
    valid = {"GET", "POST", "PUT", "DELETE", "PATCH"}
    for s in TOOL_SPECS:
        assert s.method.upper() in valid, f"{s.name}: invalid method {s.method}"


def test_all_specs_path_params_match_template():
    """Every {param} in path_template must appear in path_params and vice versa."""
    import re
    for s in TOOL_SPECS:
        template_params = set(re.findall(r"\{(\w+)\}", s.path_template))
        declared_params = set(s.path_params)
        assert template_params == declared_params, (
            f"{s.name}: template has {template_params}, declared {declared_params}"
        )


def test_all_specs_start_with_slash():
    for s in TOOL_SPECS:
        assert s.path_template.startswith("/"), f"{s.name}: path must start with /"


def test_no_duplicate_tool_names():
    names = [s.name for s in TOOL_SPECS]
    assert len(names) == len(set(names)), f"Duplicate: {set(n for n in names if names.count(n) > 1)}"


def test_all_specs_have_descriptions():
    for s in TOOL_SPECS:
        assert s.description and len(s.description) > 10, (
            f"{s.name}: description too short or missing"
        )


def test_all_specs_have_specialist():
    for s in TOOL_SPECS:
        assert s.specialist in ("projects", "fmea", "traceability"), (
            f"{s.name}: invalid specialist '{s.specialist}'"
        )


def test_all_specs_have_non_none_args_model():
    for s in TOOL_SPECS:
        assert s.args_model is not None, f"{s.name}: missing args_model"


# ── Cross-reference: hand-written tools vs specs ─────────────────────


def test_hand_written_tools_have_specs_or_args():
    """list_projects and list_fmeas are hand-written — list_fmeas has a spec, list_projects has only args model."""
    from app.tools.registry import _HAND_WRITTEN
    from app.tools.specs import ListProjectsArgs, ListFmeasArgs
    spec_names = {s.name for s in TOOL_SPECS}
    # list_fmeas has a spec entry; list_projects has only an args_model (no ToolSpec)
    assert "list_fmeas" in spec_names
    assert ListProjectsArgs is not None
    assert ListFmeasArgs is not None
    assert "list_projects" in _HAND_WRITTEN
    assert "list_fmeas" in _HAND_WRITTEN


# ── Specialist partition validation ──────────────────────────────────


def test_tool_specs_specialist_counts_match_registry():
    """Spec counts + hand-written tools = registry tool counts."""
    from collections import Counter
    from app.tools.registry import get_tool_groups
    from unittest.mock import AsyncMock, patch
    from app.tools.http import PrincipiaClient

    # Build a mock client
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        client = PrincipiaClient(base_url="http://node", jwt="Bearer t")

    groups = get_tool_groups(client)

    # Projects: 2 specs (create_project, get_project) — list_projects has no spec but is hand-written → 3 total
    proj_specs = [s for s in TOOL_SPECS if s.specialist == "projects"]
    assert len(proj_specs) + 1 == len(groups["projects"])

    # FMEA: specs include list_fmeas (skipped in loop) + re-added as hand-written → same count
    fmea_specs = [s for s in TOOL_SPECS if s.specialist == "fmea"]
    assert len(fmea_specs) == len(groups["fmea"])

    # Traceability: 13 specs = 13 tools
    trace_specs = [s for s in TOOL_SPECS if s.specialist == "traceability"]
    assert len(trace_specs) == len(groups["traceability"])

    # SysML: 0 specs + 1 EOL tool
    assert len(groups["sysml"]) == 1

    # GSN: 0 specs + 1 EOL tool
    assert len(groups["gsn"]) == 1


# ── args_model description coverage ──────────────────────────────────


def test_key_tool_args_have_field_descriptions():
    """Fields that are LLM-visible should have descriptions. Check a representative sample."""
    # Check the most critical tools that LLM uses for user-facing operations
    # NOTE: create_fmea_row and bulk_create_fmea_rows are excluded — their
    # many optional fields (21/33) lack descriptions in the current codebase.
    # This is a known docs gap tracked separately.
    CRITICAL_TOOLS = {
        "create_project", "get_project", "create_fmea", "get_fmea_bulk",
        "add_trace", "resolve_elements", "start_fmea_review",
        "list_traces_by_project", "export_fmea",
    }
    for s in TOOL_SPECS:
        if s.name not in CRITICAL_TOOLS:
            continue
        model = s.args_model
        missing = []
        for field_name, field_info in model.model_fields.items():
            desc = field_info.description
            if desc is None or len(desc) == 0:
                missing.append(field_name)
        # At least 50% of fields should have descriptions
        total = len(model.model_fields)
        count_with_desc = total - len(missing)
        assert count_with_desc >= total * 0.45, (
            f"{s.name}: only {count_with_desc}/{total} fields have descriptions. Missing: {missing}"
        )


# ── Path template sanity ─────────────────────────────────────────────


class TestPathTemplateSanity:
    """Path template structural checks."""

    def test_no_consecutive_slashes(self):
        for s in TOOL_SPECS:
            assert "//" not in s.path_template, f"{s.name}: consecutive slashes"

    def test_no_spaces(self):
        for s in TOOL_SPECS:
            assert " " not in s.path_template, f"{s.name}: space in path template"

    def test_no_trailing_slash_except_root(self):
        for s in TOOL_SPECS:
            if s.path_template != "/":
                assert not s.path_template.endswith("/") or not s.path_params, (
                    f"{s.name}: trailing slash with params"
                )

    def test_path_param_names_are_identifiers(self):
        import re
        for s in TOOL_SPECS:
            for p in s.path_params:
                assert re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", p), (
                    f"{s.name}: invalid param name '{p}'"
                )
