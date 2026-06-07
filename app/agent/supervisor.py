"""Supervisor graph.

Top-level StateGraph that orchestrates the cohort:
- `supervisor` node: LLM bound to handoff tools, routes to specialists.
- One node per specialist: runs the specialist subgraph, merges output.
- Compiled WITH the checkpointer; owns the conversation thread.
"""

from langgraph.graph import StateGraph, START, END
from langchain_core.messages import SystemMessage, AIMessage
from app.agent.state import AgentState
from app.agent.prompts.supervisor import SUPERVISOR_PROMPT
from app.config import settings


def build_supervisor(specialists: dict, model, checkpointer):
    """Build the supervisor graph.

    Args:
        specialists: dict[name, {subgraph, handoff_tool, tools}] from build_specialists().
        model: ChatOpenAI (or stub) for the supervisor routing LLM.
        checkpointer: LangGraph checkpointer (MongoDBSaver or MemorySaver).

    Returns:
        A compiled StateGraph with checkpointer.
    """
    handoff_tools = [s["handoff_tool"] for s in specialists.values()]
    bound = model.bind_tools(handoff_tools)

    async def supervisor_node(state: AgentState):
        sys_msg = SUPERVISOR_PROMPT + f"\n\nUser mode hint: {state.get('mode', 'default')}"
        reply = await bound.ainvoke([SystemMessage(content=sys_msg), *state["messages"]])
        return {"messages": [reply]}

    def route(state: AgentState):
        last = state["messages"][-1]
        calls = getattr(last, "tool_calls", None)
        if not calls:
            return END
        tool_name = calls[0]["name"]
        # Extract specialist name from handoff tool: "delegate_to_fmea" → "fmea"
        specialist_name = tool_name.replace("delegate_to_", "")
        if specialist_name in specialists:
            return specialist_name
        return END

    g = StateGraph(AgentState)

    g.add_node("supervisor", supervisor_node)

    for name, spec in specialists.items():
        async def _run_specialist(state, _sub=spec["subgraph"]):
            return await _sub.ainvoke(state)

        g.add_node(name, _run_specialist)
        g.add_edge(name, "supervisor")

    g.add_edge(START, "supervisor")
    g.add_conditional_edges(
        "supervisor",
        route,
        {**{n: n for n in specialists}, END: END},
    )

    return g.compile(checkpointer=checkpointer)
