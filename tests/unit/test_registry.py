import pytest
from unittest.mock import AsyncMock, patch
from app.tools.registry import get_tool_groups
from app.tools.http import PrincipiaClient


def _client():
    """Build a PrincipiaClient with a mocked httpx client."""
    mock_client = AsyncMock()
    with patch("httpx.AsyncClient", return_value=mock_client):
        return PrincipiaClient(base_url="http://node", jwt="Bearer t")


def test_tool_groups_partition_v1_tools():
    groups = get_tool_groups(_client())
    assert set(groups) == {"projects", "fmea", "traceability", "sysml", "gsn"}

    names = {g: {t.name for t in ts} for g, ts in groups.items()}

    # Projects (3): create_project, get_project + list_projects (2-call merge)
    assert names["projects"] == {"create_project", "get_project", "list_projects"}

    # FMEA (25) — Model + Row + ComponentProfile + Review + Export
    assert {
        "create_fmea",
        "get_fmea_bulk",
        "list_fmeas",
        "bulk_create_fmea_rows",
        "set_fmea_row_order",
        "upsert_component_profiles",
        "start_fmea_review",
        "set_fmea_finding_status",
        "export_fmea",
    }.issubset(names["fmea"])

    # Traceability (13)
    assert {
        "add_trace",
        "get_digital_thread",
        "resolve_elements",
    }.issubset(names["traceability"])

    # EOL specialists — one tool each
    assert names["sysml"] == {"run_eol_sysml"}
    assert names["gsn"] == {"run_eol_gsn"}

    # Per-specialist tool counts (no LLM context exceeds 25)
    assert (
        len(groups["projects"]),
        len(groups["fmea"]),
        len(groups["traceability"]),
        len(groups["sysml"]),
        len(groups["gsn"]),
    ) == (3, 25, 13, 1, 1)

    # Total still 43
    assert sum(len(ts) for ts in groups.values()) == 43

    all_names = {n for ns in names.values() for n in ns}
    assert "create_metamodel" not in all_names
