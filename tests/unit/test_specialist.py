import pytest
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from app.agent.graph import build_specialist


class FakeModel:
    """A stub chat model that returns scripted messages."""

    def __init__(self, scripted):
        self._s = scripted
        self._i = 0

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages, *a, **k):
        msg = self._s[self._i]
        self._i += 1
        return msg


@pytest.mark.asyncio
async def test_specialist_runs_tool_then_finishes():
    async def _echo(x: str):
        return {"echoed": x}

    tool = StructuredTool.from_function(
        coroutine=_echo, name="echo", description="echo"
    )
    scripted = [
        AIMessage(
            content="",
            tool_calls=[{"name": "echo", "args": {"x": "hi"}, "id": "1"}],
        ),
        AIMessage(content="done"),
    ]
    sub = build_specialist(
        "demo",
        "You are the demo specialist.",
        tools=[tool],
        model=FakeModel(scripted),
    )
    out = await sub.ainvoke(
        {
            "messages": [HumanMessage(content="go")],
            "jwt": "Bearer t",
            "mode": "default",
        }
    )
    assert out["messages"][-1].content == "done"
    assert any(isinstance(m, ToolMessage) for m in out["messages"])


@pytest.mark.asyncio
async def test_specialist_finishes_without_tool_call():
    async def _echo(x: str):
        return {"echoed": x}

    tool = StructuredTool.from_function(
        coroutine=_echo, name="echo", description="echo"
    )
    scripted = [
        AIMessage(content="no tools needed"),
    ]
    sub = build_specialist(
        "demo",
        "You are the demo specialist.",
        tools=[tool],
        model=FakeModel(scripted),
    )
    out = await sub.ainvoke(
        {
            "messages": [HumanMessage(content="hi")],
            "jwt": "Bearer t",
            "mode": "default",
        }
    )
    assert out["messages"][-1].content == "no tools needed"
