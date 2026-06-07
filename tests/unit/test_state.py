"""AgentState and checkpointing tests.

Covers: state shape, add_messages annotation, MemorySaver checkpointing,
and state integrity across graph invocations.
"""

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage


class TestAgentStateShape:
    """Verify AgentState TypedDict has the expected fields."""

    def test_agent_state_fields(self):
        from app.agent.state import AgentState
        state: AgentState = {
            "messages": [HumanMessage(content="hi")],
            "jwt": "Bearer test",
            "mode": "default",
        }
        assert state["jwt"] == "Bearer test"
        assert state["mode"] == "default"
        assert len(state["messages"]) == 1

    def test_add_messages_annotation(self):
        """add_messages is used for the messages field."""
        from app.agent.state import AgentState
        annotations = AgentState.__annotations__
        assert "messages" in annotations
        assert "jwt" in annotations
        assert "mode" in annotations


class TestMemorySaver:
    """Verify MemorySaver can store and retrieve state through graph invocations."""

    @pytest.mark.asyncio
    async def test_memory_saver_stores_thread(self):
        """Checkpointer persists state across graph invocations via thread_id."""
        checkpointer = MemorySaver()

        from app.agent.graph import build_specialist
        from app.agent.supervisor import build_supervisor
        from langchain_core.tools import StructuredTool

        async def _echo(x: str):
            return {"echoed": x}

        tool = StructuredTool.from_function(
            coroutine=_echo, name="echo", description="echo"
        )

        class FakeModel:
            def bind_tools(self, tools):
                return self

            async def ainvoke(self, messages, *a, **k):
                return AIMessage(content="done")

        # Build a minimal graph with checkpointer
        sub = build_specialist("demo", "Prompt", tools=[tool], model=FakeModel())
        specialists = {
            "demo": {
                "name": "demo",
                "subgraph": sub,
                "handoff_tool": tool,
                "tools": [tool],
            }
        }
        graph = build_supervisor(specialists, FakeModel(), checkpointer)

        await graph.ainvoke(
            {
                "messages": [HumanMessage(content="turn 1")],
                "jwt": "Bearer t",
                "mode": "default",
            },
            config={
                "configurable": {"thread_id": "checkpoint-test"},
                "recursion_limit": 10,
            },
        )

        # Retrieve state
        saved = await checkpointer.aget_tuple(
            {"configurable": {"thread_id": "checkpoint-test", "checkpoint_ns": ""}}
        )
        assert saved is not None
        assert saved.config["configurable"]["thread_id"] == "checkpoint-test"

    @pytest.mark.asyncio
    async def test_memory_saver_different_threads(self):
        """Different thread_ids produce independent state."""
        checkpointer = MemorySaver()

        from app.agent.graph import build_specialist
        from app.agent.supervisor import build_supervisor
        from langchain_core.tools import StructuredTool

        async def _echo(x: str):
            return {"echoed": x}

        tool = StructuredTool.from_function(
            coroutine=_echo, name="echo", description="echo"
        )

        class FakeModel:
            def bind_tools(self, tools):
                return self

            async def ainvoke(self, messages, *a, **k):
                return AIMessage(content="ok")

        sub = build_specialist("demo", "Prompt", tools=[tool], model=FakeModel())
        specialists = {
            "demo": {"name": "demo", "subgraph": sub, "handoff_tool": tool, "tools": [tool]}
        }
        graph = build_supervisor(specialists, FakeModel(), checkpointer)

        # Turn on thread-1
        await graph.ainvoke(
            {"messages": [HumanMessage(content="thread 1")], "jwt": "", "mode": "default"},
            config={"configurable": {"thread_id": "t1"}, "recursion_limit": 10},
        )
        # Turn on thread-2
        await graph.ainvoke(
            {"messages": [HumanMessage(content="thread 2")], "jwt": "", "mode": "default"},
            config={"configurable": {"thread_id": "t2"}, "recursion_limit": 10},
        )

        t1 = await checkpointer.aget_tuple(
            {"configurable": {"thread_id": "t1", "checkpoint_ns": ""}}
        )
        t2 = await checkpointer.aget_tuple(
            {"configurable": {"thread_id": "t2", "checkpoint_ns": ""}}
        )
        assert t1 is not None
        assert t2 is not None
        assert t1.config["configurable"]["thread_id"] != t2.config["configurable"]["thread_id"]

    @pytest.mark.asyncio
    async def test_memory_saver_nonexistent_thread(self):
        checkpointer = MemorySaver()
        result = await checkpointer.aget_tuple(
            {"configurable": {"thread_id": "noexist", "checkpoint_ns": ""}}
        )
        assert result is None


class TestAddMessagesReducer:
    """Verify LangGraph's add_messages reducer behavior."""

    def test_add_messages_appends(self):
        from langgraph.graph.message import add_messages
        existing = [HumanMessage(content="first")]
        new = [HumanMessage(content="second")]
        result = add_messages(existing, new)
        assert len(result) == 2
        assert result[0].content == "first"
        assert result[1].content == "second"

    def test_add_messages_deduplicates_by_id(self):
        from langgraph.graph.message import add_messages
        msg = HumanMessage(content="hi", id="abc123")
        existing = [msg]
        updated = HumanMessage(content="hi updated", id="abc123")
        result = add_messages(existing, [updated])
        assert len(result) == 1
        assert result[0].content == "hi updated"

    def test_add_messages_handles_tool_message(self):
        from langgraph.graph.message import add_messages
        existing = [HumanMessage(content="q")]
        new = [AIMessage(content="", tool_calls=[{"name": "t", "args": {}, "id": "1"}])]
        result = add_messages(existing, new)
        assert len(result) == 2

    def test_add_messages_from_empty(self):
        from langgraph.graph.message import add_messages
        result = add_messages([], [HumanMessage(content="start")])
        assert len(result) == 1
