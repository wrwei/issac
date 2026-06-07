from typing import Any
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str
    userId: str
    threadId: str
    mode: str = "default"
    conversationHistory: list[dict[str, Any]] = Field(default_factory=list)
    currentProjectId: str | None = None
    currentDsmId: str | None = None
    currentSysmlModelId: str | None = None
    currentGsnModelId: str | None = None


class ToolResult(BaseModel):
    toolName: str
    toolInput: dict[str, Any]
    toolResult: Any


class ChatResponse(BaseModel):
    message: str
    threadId: str
    toolResults: list[ToolResult] = Field(default_factory=list)
    usage: dict[str, Any] = Field(default_factory=dict)
