"""Supervisor edge-case tests.

Covers: unknown tool name routing, invalid specialist name, multi-delegation,
mode hint in prompt, supervisor finishing without delegation, and recursion
boundary.
"""

import pytest
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.agent.supervisor import build_supervisor
from app.agent.graph import build_specialist


class FakeModel:
    def __init__(self, scripted):
        self._s = scripted
        self._i = 0
        self._bound_tools = []

    def bind_tools(self, tools):
        self._bound_tools = tools
        return self

    async def ainvoke(self, messages, *a, **k):
        msg = self._s[self._i]
        self._i = min(self._i + 1, len(self._s) - 1)  # don't go past end
        return msg


def _make_echo_specialist(name: str):
    async def _echo_specialist(message: str):
        return {"echoed_by": name, "original": message}

    tool = StructuredTool.from_function(
        coroutine=_echo_specialist,
        name=f"echo_{name}",
        description=f"Echo tool for {name}",
    )
    model = FakeModel([
        AIMessage(content="", tool_calls=[
            {"name": f"echo_{name}", "args": {"message": f"hello from {name}"}, "id": "1"}
        ]),
        AIMessage(content=f"Response from {name}"),
    ])
    return build_specialist(name, f"You are {name}.", tools=[tool], model=model)


def _make_handoff_tool(name: str):
    async def _handoff(rationale: str = ""):
        return Command(goto=name)

    return StructuredTool.from_function(
        coroutine=_handoff,
        name=f"delegate_to_{name}",
        description=f"Delegate to {name}",
        args_schema=None,
    )


def _build_specialists(*names):
    specialists = {}
    for name in names:
        subgraph = _make_echo_specialist(name)
        handoff = _make_handoff_tool(name)
        specialists[name] = {
            "name": name,
            "subgraph": subgraph,
            "handoff_tool": handoff,
            "tools": [],
        }
    return specialists


# ── Unknown tool name routing ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_supervisor_unknown_tool_name_goes_to_end():
    """If the LLM calls a tool that doesn't match any specialist, route to END."""
    specs = _build_specialists("projects", "fmea")
    sup_model = FakeModel([
        AIMessage(
            content="",
            tool_calls=[{"name": "delegate_to_nonexistent", "args": {}, "id": "s1"}],
        ),
    ])

    checkpointer = MemorySaver()
    graph = build_supervisor(specs, sup_model, checkpointer)

    out = await graph.ainvoke(
        {"messages": [HumanMessage(content="test")], "jwt": "Bearer t", "mode": "default"},
        config={"configurable": {"thread_id": "t1"}, "recursion_limit": 15},
    )
    # Should end without crashing — final message is the supervisor's tool-call msg
    assert len(out["messages"]) > 0


# ── Multi-delegation (cross-domain) ───────────────────────────────────


@pytest.mark.asyncio
async def test_supervisor_cross_domain_delegation():
    """Supervisor delegates to two specialists in sequence, then finishes."""
    specs = _build_specialists("fmea", "traceability")
    sup_model = FakeModel([
        AIMessage(content="", tool_calls=[
            {"name": "delegate_to_fmea", "args": {"rationale": "find the row"}, "id": "s1"}
        ]),
        AIMessage(content="", tool_calls=[
            {"name": "delegate_to_traceability", "args": {"rationale": "link it"}, "id": "s2"}
        ]),
        AIMessage(content="Done — row found and linked."),
    ])

    checkpointer = MemorySaver()
    graph = build_supervisor(specs, sup_model, checkpointer)

    out = await graph.ainvoke(
        {"messages": [HumanMessage(content="link this to the part")], "jwt": "Bearer t", "mode": "default"},
        config={"configurable": {"thread_id": "t2"}, "recursion_limit": 15},
    )
    assert "Done" in out["messages"][-1].content
    # Should have messages from both specialists
    fmea_msgs = [m for m in out["messages"] if isinstance(m, AIMessage) and "fmea" in str(m.content)]
    trace_msgs = [m for m in out["messages"] if isinstance(m, AIMessage) and "traceability" in str(m.content)]
    assert len(fmea_msgs) >= 1
    assert len(trace_msgs) >= 1


# ── Mode hint is included in supervisor prompt ───────────────────────


@pytest.mark.asyncio
async def test_mode_hint_in_supervisor_prompt():
    """The supervisor prompt includes the mode hint."""
    captured_messages = []

    class CapturingModel:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages, *a, **k):
            captured_messages.extend(messages)
            return AIMessage(content="ok")

    specs = _build_specialists("projects")
    checkpointer = MemorySaver()
    graph = build_supervisor(specs, CapturingModel(), checkpointer)

    await graph.ainvoke(
        {"messages": [HumanMessage(content="test")], "jwt": "Bearer t", "mode": "gsn"},
        config={"configurable": {"thread_id": "t_mode"}, "recursion_limit": 15},
    )

    from langchain_core.messages import SystemMessage
    sys_msg = [m for m in captured_messages if isinstance(m, SystemMessage)][0]
    assert "gsn" in sys_msg.content


# ── Supervisor without any specialists ───────────────────────────────


@pytest.mark.asyncio
async def test_supervisor_with_empty_specialists():
    """Supervisor with no specialists should still function (answer directly)."""
    sup_model = FakeModel([
        AIMessage(content="I can't help with that right now."),
    ])
    checkpointer = MemorySaver()
    graph = build_supervisor({}, sup_model, checkpointer)

    out = await graph.ainvoke(
        {"messages": [HumanMessage(content="help")], "jwt": "Bearer t", "mode": "default"},
        config={"configurable": {"thread_id": "t_empty"}, "recursion_limit": 15},
    )
    assert out["messages"][-1].content == "I can't help with that right now."


# ── Recursion limit boundary ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_supervisor_respects_recursion_limit():
    """A looping supervisor should hit the recursion limit and raise."""
    specs = _build_specialists("projects")
    # Model that always delegates to projects — creates infinite loop
    sup_model = FakeModel([
        AIMessage(content="", tool_calls=[
            {"name": "delegate_to_projects", "args": {"rationale": "loop"}, "id": "s1"}
        ]),
        # After specialist returns, supervisor delegates again...
        AIMessage(content="", tool_calls=[
            {"name": "delegate_to_projects", "args": {"rationale": "still looping"}, "id": "s2"}
        ]),
        # And again... etc. But recursion_limit should catch it.
    ])

    # Extend the scripted list to last past the recursion limit
    sup_model._s = sup_model._s * 10

    checkpointer = MemorySaver()
    graph = build_supervisor(specs, sup_model, checkpointer)

    with pytest.raises(Exception):  # GraphRecursionError or similar
        await graph.ainvoke(
            {"messages": [HumanMessage(content="loop forever")], "jwt": "Bearer t", "mode": "default"},
            config={"configurable": {"thread_id": "t_loop"}, "recursion_limit": 2},
        )


# ── Specialists handoff tools match registry ──────────────────────────


def test_handoff_tool_naming_convention():
    """Handoff tools must follow delegate_to_{name} pattern."""
    from app.agent.specialists import _make_handoff_tool
    tool = _make_handoff_tool("fmea", "Routes to FMEA specialist")
    assert tool.name == "delegate_to_fmea"
    assert "FMEA" in tool.description


# ── Checkpointing across turns ───────────────────────────────────────


@pytest.mark.asyncio
async def test_supervisor_checkpoints_across_turns():
    """Multi-turn conversation with the same thread_id maintains state."""
    specs = _build_specialists("projects")
    sup_model = FakeModel([
        AIMessage(content="First response."),
    ])
    checkpointer = MemorySaver()
    graph = build_supervisor(specs, sup_model, checkpointer)

    # Turn 1
    out1 = await graph.ainvoke(
        {"messages": [HumanMessage(content="turn 1")], "jwt": "Bearer t", "mode": "default"},
        config={"configurable": {"thread_id": "checkpoint_t"}, "recursion_limit": 15},
    )
    # Turn 2 — should have accumulated messages
    sup_model._i = 0  # reset to reuse the scripted model
    out2 = await graph.ainvoke(
        {"messages": [HumanMessage(content="turn 2")], "jwt": "Bearer t", "mode": "default"},
        config={"configurable": {"thread_id": "checkpoint_t"}, "recursion_limit": 15},
    )
    # Turn 2 should have all messages (turn 1 + turn 2)
    assert len(out2["messages"]) > len(out1["messages"])
    # The first HumanMessage should still be present
    human_msgs = [m for m in out2["messages"] if isinstance(m, HumanMessage)]
    assert any("turn 1" in m.content for m in human_msgs)
    assert any("turn 2" in m.content for m in human_msgs)
