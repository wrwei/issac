"""Specialist subgraph factory.

Each specialist is a two-node agent ⇄ tools loop, bound to only its domain
tools and prefixed with its domain system prompt.  Compiled WITHOUT its own
checkpointer — the supervisor owns the thread.
"""

from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode
from langchain_core.messages import SystemMessage
from app.agent.state import AgentState


def build_specialist(name: str, system_prompt: str, tools, model):
    """Build a specialist subgraph.

    Args:
        name: specialist name (e.g. "fmea") — used for node naming / debugging.
        system_prompt: domain-specific system prompt prepended to messages.
        tools: list of LangChain BaseTool instances.
        model: ChatOpenAI (or stub) that supports .bind_tools(tools).

    Returns:
        A compiled StateGraph (no checkpointer).
    """
    bound = model.bind_tools(tools)

    async def agent_node(state: AgentState):
        msgs = [SystemMessage(content=system_prompt), *state["messages"]]
        reply = await bound.ainvoke(msgs)
        return {"messages": [reply]}

    def route(state: AgentState):
        last = state["messages"][-1]
        return "tools" if getattr(last, "tool_calls", None) else END

    g = StateGraph(AgentState)
    g.add_node("agent", agent_node)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route, {"tools": "tools", END: END})
    g.add_edge("tools", "agent")
    return g.compile()
