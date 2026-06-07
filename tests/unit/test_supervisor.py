"""Supervisor graph tests with stub LLMs.

Tests that the supervisor routes to specialists, runs their subgraphs,
and merges results.
"""

import pytest
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import MemorySaver
from app.agent.supervisor import build_supervisor


class FakeModel:
    """A stub chat model that returns scripted messages."""

    def __init__(self, scripted):
        self._s = scripted
        self._i = 0

    def bind_tools(self, tools):
        self._bound_tools = tools
        return self

    async def ainvoke(self, messages, *a, **k):
        msg = self._s[self._i]
        self._i += 1
        return msg


def _make_echo_specialist(name: str):
    """Build a minimal specialist that echoes a message via a tool."""
    async def _echo_specialist(message: str):
        return {"echoed_by": name, "original": message}

    tool = StructuredTool.from_function(
        coroutine=_echo_specialist,
        name=f"echo_{name}",
        description=f"Echo tool for {name}",
    )

    from app.agent.graph import build_specialist

    # Script: call the echo tool, then finish
    model = FakeModel([
        AIMessage(
            content="",
            tool_calls=[
                {"name": f"echo_{name}", "args": {"message": f"hello from {name}"}, "id": "1"}
            ],
        ),
        AIMessage(content=f"Response from {name}"),
    ])
    subgraph = build_specialist(name, f"You are {name}.", tools=[tool], model=model)
    return subgraph


def _make_handoff_tool(name: str):
    async def _handoff(rationale: str = ""):
        from langgraph.types import Command
        return Command(goto=name)

    return StructuredTool.from_function(
        coroutine=_handoff,
        name=f"delegate_to_{name}",
        description=f"Delegate to {name}",
        args_schema=None,
    )


@pytest.mark.asyncio
async def test_supervisor_routes_to_specialist_and_finishes():
    """Supervisor delegates to one specialist, specialist runs, supervisor finishes."""
    # Build test specialists
    specialists = {}
    for name in ["projects", "fmea"]:
        subgraph = _make_echo_specialist(name)
        handoff = _make_handoff_tool(name)
        specialists[name] = {
            "name": name,
            "subgraph": subgraph,
            "handoff_tool": handoff,
            "tools": [],
        }

    # Supervisor model: first delegates to fmea, then finishes
    sup_model = FakeModel([
        AIMessage(
            content="",
            tool_calls=[
                {"name": "delegate_to_fmea", "args": {"rationale": "FMEA analysis needed"}, "id": "s1"}
            ],
        ),
        AIMessage(content="The FMEA analysis is complete. Here are your results."),
    ])

    checkpointer = MemorySaver()
    graph = build_supervisor(specialists, sup_model, checkpointer)

    out = await graph.ainvoke(
        {
            "messages": [HumanMessage(content="analyse FMEA for my engine")],
            "jwt": "Bearer t",
            "mode": "default",
        },
        config={
            "configurable": {"thread_id": "t1"},
            "recursion_limit": 15,
        },
    )

    # Final message should be from the supervisor
    assert isinstance(out["messages"][-1], AIMessage)
    assert "FMEA" in out["messages"][-1].content


@pytest.mark.asyncio
async def test_supervisor_ends_without_delegation():
    """Supervisor handles a simple request without delegating."""
    specialists = {}
    for name in ["projects"]:
        subgraph = _make_echo_specialist(name)
        handoff = _make_handoff_tool(name)
        specialists[name] = {
            "name": name,
            "subgraph": subgraph,
            "handoff_tool": handoff,
            "tools": [],
        }

    # Supervisor model: answers directly
    sup_model = FakeModel([
        AIMessage(content="Hello! I'm Isaac. How can I help you today?"),
    ])

    checkpointer = MemorySaver()
    graph = build_supervisor(specialists, sup_model, checkpointer)

    out = await graph.ainvoke(
        {
            "messages": [HumanMessage(content="Hi there")],
            "jwt": "Bearer t",
            "mode": "default",
        },
        config={
            "configurable": {"thread_id": "t2"},
            "recursion_limit": 15,
        },
    )

    assert out["messages"][-1].content == "Hello! I'm Isaac. How can I help you today?"
