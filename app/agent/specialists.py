"""Specialist registry.

build_specialists(client, model) — wires each specialist's prompt, tool group,
subgraph, and handoff tool into a dict ready for the supervisor.
"""

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from langgraph.types import Command

from app.agent.graph import build_specialist
from app.agent.prompts import fmea as fmea_prompt
from app.agent.prompts import traceability as traceability_prompt
from app.agent.prompts.select import build_system_prompt
from app.tools.registry import get_tool_groups
from app.tools.http import PrincipiaClient


class HandoffArgs(BaseModel):
    rationale: str = Field(
        default="",
        description="Brief reason for delegating to this specialist",
    )


def _make_handoff_tool(name: str, description: str) -> StructuredTool:
    """Create a handoff tool that emits a Command(goto=<name>)."""

    async def _handoff(rationale: str = ""):
        return Command(goto=name)

    return StructuredTool.from_function(
        coroutine=_handoff,
        name=f"delegate_to_{name}",
        description=description,
        args_schema=HandoffArgs,
    )


SPECIALIST_META = [
    {
        "name": "projects",
        "description": "Route to the Projects specialist — project CRUD (create, list, get).",
        "prompt_key": "default",
        "tool_group": "projects",
    },
    {
        "name": "fmea",
        "description": "Route to the FMEA specialist — reliability analysis, FMECA/FMEDA, AI Critique reviews, export.",
        "prompt_key": None,  # uses fmea prompt directly
        "tool_group": "fmea",
    },
    {
        "name": "traceability",
        "description": "Route to the Traceability specialist — cross-model links, digital thread.",
        "prompt_key": None,  # uses traceability prompt directly
        "tool_group": "traceability",
    },
    {
        "name": "sysml",
        "description": "Route to the SysML specialist — EOL scripting against SysML v2 models.",
        "prompt_key": "domain-model",  # base; actual mode selection is per-request
        "tool_group": "sysml",
    },
    {
        "name": "gsn",
        "description": "Route to the GSN specialist — EOL scripting against GSN/SACM models.",
        "prompt_key": "gsn",
        "tool_group": "gsn",
    },
]


def _compose_specialist_prompt(meta: dict, mode: str, context_info: str) -> str:
    """Build the full system prompt for a specialist."""
    if meta["prompt_key"] is None:
        # Non-mode specialists (FMEA, Traceability) — use their own prompt
        if meta["name"] == "fmea":
            return f"{fmea_prompt.PROMPT}\n\n{context_info}"
        if meta["name"] == "traceability":
            return f"{traceability_prompt.PROMPT}\n\n{context_info}"
        # fallback
        return build_system_prompt("default", context_info)
    return build_system_prompt(meta["prompt_key"], context_info)


def build_specialists(
    client: PrincipiaClient, model, mode: str = "default"
) -> dict:
    """Build all specialist subgraphs + handoff tools.

    Returns:
        dict[str, dict] with keys: name, subgraph, handoff_tool, tools
    """
    tool_groups = get_tool_groups(client)
    context_info = ""  # per-request context is added by the /ai/chat handler
    specialists = {}

    for meta in SPECIALIST_META:
        name = meta["name"]
        tools = tool_groups.get(meta["tool_group"], [])
        prompt = _compose_specialist_prompt(meta, mode, context_info)
        subgraph = build_specialist(name, prompt, tools, model)
        handoff = _make_handoff_tool(name, meta["description"])
        specialists[name] = {
            "name": name,
            "subgraph": subgraph,
            "handoff_tool": handoff,
            "tools": tools,
        }

    return specialists
