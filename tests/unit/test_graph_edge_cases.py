"""Specialist subgraph edge-case tests.

Covers: multiple tool calls in one AI message, tool execution errors,
concurrent tool calls, empty messages, and state pass-through.
"""

import pytest
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import StructuredTool

from app.agent.graph import build_specialist


class FakeModel:
    """Stub that returns scripted messages."""

    def __init__(self, scripted):
        self._s = scripted
        self._i = 0

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages, *a, **k):
        msg = self._s[self._i]
        self._i += 1
        return msg


# ── Multiple tool calls in one message ────────────────────────────────


@pytest.mark.asyncio
async def test_specialist_handles_multiple_tool_calls():
    """LangGraph ToolNode handles multiple parallel tool calls from one AI msg."""
    async def _echo(x: str):
        return {"echoed": x}

    async def _reverse(x: str):
        return {"reversed": x[::-1]}

    tools = [
        StructuredTool.from_function(coroutine=_echo, name="echo", description="echo"),
        StructuredTool.from_function(coroutine=_reverse, name="reverse", description="reverse"),
    ]

    scripted = [
        AIMessage(
            content="",
            tool_calls=[
                {"name": "echo", "args": {"x": "hello"}, "id": "1"},
                {"name": "reverse", "args": {"x": "hello"}, "id": "2"},
            ],
        ),
        AIMessage(content="done both"),
    ]
    sub = build_specialist("demo", "Prompt", tools=tools, model=FakeModel(scripted))
    out = await sub.ainvoke(
        {"messages": [HumanMessage(content="go")], "jwt": "Bearer t", "mode": "default"}
    )
    assert out["messages"][-1].content == "done both"
    tool_messages = [m for m in out["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 2


# ── Tool execution error ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_specialist_handles_tool_error_gracefully():
    """LangGraph 1.x raises tool errors by default. Test that the exception propagates."""
    async def _broken(x: str):
        raise ValueError("intentional tool error")

    tools = [
        StructuredTool.from_function(coroutine=_broken, name="broken", description="always fails"),
    ]

    scripted = [
        AIMessage(
            content="",
            tool_calls=[{"name": "broken", "args": {"x": "test"}, "id": "1"}],
        ),
        AIMessage(content="recovered from error"),
    ]
    sub = build_specialist("demo", "Prompt", tools=tools, model=FakeModel(scripted))

    # LangGraph 1.x default: tool errors are re-raised
    with pytest.raises(ValueError, match="intentional tool error"):
        await sub.ainvoke(
            {"messages": [HumanMessage(content="go")], "jwt": "Bearer t", "mode": "default"}
        )


# ── JWT pass-through ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_specialist_preserves_jwt_in_state():
    async def _echo(x: str):
        return {"echoed": x}

    tools = [StructuredTool.from_function(coroutine=_echo, name="echo", description="echo")]
    scripted = [AIMessage(content="done")]
    sub = build_specialist("demo", "Prompt", tools=tools, model=FakeModel(scripted))
    out = await sub.ainvoke(
        {"messages": [HumanMessage(content="go")], "jwt": "Bearer SECRET", "mode": "default"}
    )
    assert out["jwt"] == "Bearer SECRET"


# ── Mode pass-through ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_specialist_preserves_mode_in_state():
    async def _echo(x: str):
        return {"echoed": x}

    tools = [StructuredTool.from_function(coroutine=_echo, name="echo", description="echo")]
    scripted = [AIMessage(content="done")]
    sub = build_specialist("demo", "Prompt", tools=tools, model=FakeModel(scripted))
    out = await sub.ainvoke(
        {"messages": [HumanMessage(content="go")], "jwt": "Bearer t", "mode": "gsn"}
    )
    assert out["mode"] == "gsn"


# ── Empty messages list ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_specialist_with_empty_messages():
    """Specialist with no messages — system prompt only."""
    async def _echo(x: str):
        return {"echoed": x}

    tools = [StructuredTool.from_function(coroutine=_echo, name="echo", description="echo")]
    scripted = [AIMessage(content="still works")]
    sub = build_specialist("demo", "You are demo.", tools=tools, model=FakeModel(scripted))
    out = await sub.ainvoke(
        {"messages": [], "jwt": "Bearer t", "mode": "default"}
    )
    assert out["messages"][-1].content == "still works"


# ── Multiple rounds of tool use ──────────────────────────────────────


@pytest.mark.asyncio
async def test_specialist_multiple_tool_rounds():
    """Specialist can call a tool, get results, call another tool."""
    async def _step1(x: str):
        return {"result": f"step1: {x}"}

    async def _step2(y: str):
        return {"result": f"step2: {y}"}

    tools = [
        StructuredTool.from_function(coroutine=_step1, name="step1", description="step 1"),
        StructuredTool.from_function(coroutine=_step2, name="step2", description="step 2"),
    ]
    scripted = [
        AIMessage(content="", tool_calls=[{"name": "step1", "args": {"x": "a"}, "id": "1"}]),
        AIMessage(content="", tool_calls=[{"name": "step2", "args": {"y": "b"}, "id": "2"}]),
        AIMessage(content="final answer"),
    ]
    sub = build_specialist("demo", "Prompt", tools=tools, model=FakeModel(scripted))
    out = await sub.ainvoke(
        {"messages": [HumanMessage(content="go")], "jwt": "Bearer t", "mode": "default"}
    )
    assert out["messages"][-1].content == "final answer"
    tool_messages = [m for m in out["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 2


# ── State message accumulation ───────────────────────────────────────


@pytest.mark.asyncio
async def test_specialist_accumulates_messages_via_add_messages():
    """The AgentState uses Annotated[list, add_messages] — messages accumulate."""
    async def _echo(x: str):
        return {"echoed": x}

    tools = [StructuredTool.from_function(coroutine=_echo, name="echo", description="echo")]
    scripted = [
        AIMessage(content="", tool_calls=[{"name": "echo", "args": {"x": "hi"}, "id": "1"}]),
        AIMessage(content="done"),
    ]
    sub = build_specialist("demo", "Prompt", tools=tools, model=FakeModel(scripted))
    out = await sub.ainvoke(
        {"messages": [HumanMessage(content="go")], "jwt": "Bearer t", "mode": "default"}
    )
    # Should have: HumanMessage, AIMessage(go), AIMessage(call tool), ToolMessage, AIMessage(done)
    assert len(out["messages"]) >= 4


# ── System prompt is prepended ───────────────────────────────────────


@pytest.mark.asyncio
async def test_specialist_prepends_system_prompt():
    """Verify the system prompt is passed to the model."""
    captured_prompts = []

    class CapturingModel:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages, *a, **k):
            captured_prompts.extend(messages)
            return AIMessage(content="ok")

    async def _echo(x: str):
        return {"echoed": x}

    tools = [StructuredTool.from_function(coroutine=_echo, name="echo", description="echo")]
    sub = build_specialist("demo", "SPECIALIST SYSTEM PROMPT", tools=tools, model=CapturingModel())
    await sub.ainvoke(
        {"messages": [HumanMessage(content="go")], "jwt": "Bearer t", "mode": "default"}
    )
    from langchain_core.messages import SystemMessage
    sys_msgs = [m for m in captured_prompts if isinstance(m, SystemMessage)]
    assert len(sys_msgs) == 1
    assert sys_msgs[0].content == "SPECIALIST SYSTEM PROMPT"
