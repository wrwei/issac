from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    jwt: str  # opaque pass-through; never logged, never an LLM-visible arg
    mode: str  # routing hint for the supervisor
