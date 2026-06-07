"""Chat endpoint error-case integration tests.

Covers: missing/invalid authorization, bad request bodies, error recovery,
empty messages, and edge-case payloads.
"""

import pytest
from asgi_lifespan import LifespanManager
from httpx import AsyncClient, ASGITransport
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from app.main import app, get_model_dep
from app.routers import chat as chat_router


class FakeModel:
    """Stub that always returns a fixed message."""

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages, *a, **k):
        return AIMessage(content="hello from agent")


class ErrorModel:
    """Stub that raises an exception — triggers the error handler."""

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages, *a, **k):
        raise RuntimeError("LLM failure")


@pytest.fixture(autouse=True)
def override_deps():
    app.dependency_overrides[get_model_dep] = lambda: FakeModel()
    chat_router.router.state_checkpointer = MemorySaver()
    yield
    app.dependency_overrides.clear()


# ── Successful cases (already covered, but we ensure they don't regress) ──


@pytest.mark.asyncio
async def test_chat_without_authorization_header():
    """Calling without Authorization should still succeed (it's optional)."""
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                json={
                    "message": "hi",
                    "userId": "u1",
                    "threadId": "t_noauth",
                    "mode": "default",
                },
            )
    assert r.status_code == 200
    body = r.json()
    assert body["message"] == "hello from agent"


@pytest.mark.asyncio
async def test_chat_with_empty_message():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t"},
                json={
                    "message": "",
                    "userId": "u1",
                    "threadId": "t_empty",
                    "mode": "default",
                },
            )
    assert r.status_code == 200
    body = r.json()
    assert body["threadId"] == "t_empty"


@pytest.mark.asyncio
async def test_chat_with_conversation_history():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t"},
                json={
                    "message": "continue",
                    "userId": "u1",
                    "threadId": "t_history",
                    "mode": "default",
                    "conversationHistory": [
                        {"role": "user", "content": "previous message"},
                        {"role": "assistant", "content": "previous response"},
                    ],
                },
            )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_chat_with_all_context_ids():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t"},
                json={
                    "message": "test",
                    "userId": "u1",
                    "threadId": "t_full_context",
                    "mode": "gsn",
                    "currentProjectId": "proj-001",
                    "currentDsmId": "dsm-001",
                    "currentSysmlModelId": "sysml-001",
                    "currentGsnModelId": "gsn-001",
                },
            )
    assert r.status_code == 200
    body = r.json()
    assert body["threadId"] == "t_full_context"


# ── Error recovery ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_error_returns_graceful_message():
    """When the graph raises, we return a graceful error message."""
    app.dependency_overrides[get_model_dep] = lambda: ErrorModel()

    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t"},
                json={
                    "message": "hi",
                    "userId": "u1",
                    "threadId": "t_error",
                    "mode": "default",
                },
            )
    assert r.status_code == 200
    body = r.json()
    assert "couldn't complete" in body["message"].lower()
    assert body["threadId"] == "t_error"
    assert body["toolResults"] == []
    assert body["usage"] == {}

    # Restore
    app.dependency_overrides[get_model_dep] = lambda: FakeModel()


# ── Missing required fields ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_missing_message_returns_422():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t"},
                json={
                    "userId": "u1",
                    "threadId": "t1",
                },
            )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_chat_missing_user_id_returns_422():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t"},
                json={
                    "message": "hi",
                    "threadId": "t1",
                },
            )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_chat_missing_thread_id_returns_422():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t"},
                json={
                    "message": "hi",
                    "userId": "u1",
                },
            )
    assert r.status_code == 422


# ── Invalid JSON body ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_invalid_json_returns_422():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t", "Content-Type": "application/json"},
                content=b"this is not json",
            )
    assert r.status_code == 400 or r.status_code == 422


# ── Wrong content type ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_wrong_content_type():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t", "Content-Type": "text/plain"},
                content=b"plain text",
            )
    assert r.status_code in (400, 415, 422)


# ── Response shape validation ───────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_response_matches_chat_response_schema():
    """Verify the response matches the ChatResponse Pydantic model."""
    from app.models.schemas import ChatResponse

    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer t"},
                json={
                    "message": "hi",
                    "userId": "u1",
                    "threadId": "t_schema",
                    "mode": "default",
                },
            )
    body = r.json()
    # Validate against Pydantic model
    validated = ChatResponse(**body)
    assert validated.message == "hello from agent"
    assert validated.threadId == "t_schema"
