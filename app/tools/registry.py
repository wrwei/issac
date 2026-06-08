"""Per-specialist tool grouping.

get_tool_groups(client) → {specialist_name: [BaseTool, ...]}
"""

from collections import defaultdict

from app.tools.specs import TOOL_SPECS
from app.tools.factory import make_rest_tool
from app.tools.project_tools import make_list_projects_tool
from app.tools.fmea_tools import make_list_fmeas_tool
from app.tools.eol_tools import make_eol_tools
from app.tools.http import PrincipiaClient

# Spec names that have hand-written replacements — skip them in the loop.
_HAND_WRITTEN = {"list_projects", "list_fmeas"}


def get_tool_groups(client: PrincipiaClient) -> dict[str, list]:
    groups: dict[str, list] = defaultdict(list)

    for spec in TOOL_SPECS:
        if spec.name in _HAND_WRITTEN:
            continue
        groups[spec.specialist].append(make_rest_tool(spec, client))

    # Hand-written tools
    groups["projects"].append(make_list_projects_tool(client))
    groups["fmea"].append(make_list_fmeas_tool(client))

    sysml, gsn = make_eol_tools(client)
    groups["sysml"].append(sysml)
    groups["gsn"].append(gsn)

    return dict(groups)
