"""POST /ai/chat — the main agent endpoint."""

from fastapi import APIRouter, Depends, Header
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage

from app.models.schemas import ChatRequest, ChatResponse, ToolResult
from app.agent.supervisor import build_supervisor
from app.agent.specialists import build_specialists
from app.agent.llm import build_llm
from app.tools.http import PrincipiaClient
from app.config import settings

router = APIRouter()


def get_model_dep():
    """Overrideable in tests (dependency override)."""
    return build_llm()


def get_checkpointer():
    """Set by app lifespan; patched in tests."""
    return getattr(router, "state_checkpointer", None)


def _context_info(req: ChatRequest) -> str:
    """Build the per-request 'Current Context' block.

    Format per API_REFERENCE.md §8 — must match legacy Isaac verbatim.
    """
    lines = [f"User ID: {req.userId}"]
    if req.currentProjectId:
        lines.append(f"Current Project ID: {req.currentProjectId}")
    if req.currentDsmId:
        lines.append(f"Current DSM/Model ID: {req.currentDsmId}")
    if req.currentSysmlModelId:
        lines.append(f"Current SysML v2 Model ID: {req.currentSysmlModelId}")
        lines.append(
            '**IMPORTANT:** When using the `run_eol_sysml` tool, always pass '
            f'sysmlModelId="{req.currentSysmlModelId}" to scope queries to the '
            "user's current model."
        )
    if req.currentGsnModelId:
        lines.append(f"Current GSN Model ID: {req.currentGsnModelId}")
        lines.append(
            '**IMPORTANT:** When using the `run_eol_gsn` tool, always pass '
            f'gsnModelId="{req.currentGsnModelId}" to scope queries to the '
            "user's current model."
        )
    return "## Current Context\n" + "\n".join(lines)


@router.post("/ai/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    authorization: str | None = Header(default=None),
    model=Depends(get_model_dep),
):
    client = PrincipiaClient(settings.node_api_url, authorization)
    specialists = build_specialists(client, model, mode=req.mode)

    checkpointer = get_checkpointer()
    graph = build_supervisor(specialists, model, checkpointer)

    ctx = _context_info(req)
    messages = [
        SystemMessage(content=ctx),
        *req.conversationHistory,
        HumanMessage(content=req.message),
    ]

    try:
        result = await graph.ainvoke(
            {
                "messages": messages,
                "jwt": authorization or "",
                "mode": req.mode,
            },
            config={
                "configurable": {"thread_id": req.threadId},
                "recursion_limit": settings.recursion_limit,
            },
        )
    except Exception:
        return ChatResponse(
            message=(
                "I couldn't complete this request after several attempts. "
                "Please try rephrasing or breaking it into smaller steps."
            ),
            threadId=req.threadId,
            toolResults=[],
            usage={},
        )

    msgs = result.get("messages", [])
    final = next(
        (
            m.content
            for m in reversed(msgs)
            if isinstance(m, AIMessage) and m.content
        ),
        "",
    )
    tool_results = [
        ToolResult(
            toolName=getattr(m, "name", "tool"),
            toolInput={},
            toolResult=m.content,
        )
        for m in msgs
        if isinstance(m, ToolMessage)
    ]

    return ChatResponse(
        message=final or "I couldn't complete this request.",
        threadId=req.threadId,
        toolResults=tool_results,
        usage={},
    )
