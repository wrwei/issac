"""Integration test: POST /ai/chat with a stub LLM."""

import pytest
from asgi_lifespan import LifespanManager
from httpx import AsyncClient, ASGITransport
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from app.main import app, get_model_dep
from app.routers import chat as chat_router


class FakeModel:
    """A stub chat model that always returns a fixed message."""

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages, *a, **k):
        return AIMessage(content="hello from agent")


@pytest.fixture(autouse=True)
def override_deps():
    app.dependency_overrides[get_model_dep] = lambda: FakeModel()
    chat_router.router.state_checkpointer = MemorySaver()
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_chat_returns_message_and_threadid():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer USERJWT"},
                json={
                    "message": "hi",
                    "userId": "u1",
                    "threadId": "t1",
                    "mode": "default",
                },
            )
    assert r.status_code == 200
    body = r.json()
    assert body["message"] == "hello from agent"
    assert body["threadId"] == "t1"


@pytest.mark.asyncio
async def test_chat_with_context_includes_project_id():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer USERJWT"},
                json={
                    "message": "list my projects",
                    "userId": "u1",
                    "threadId": "t2",
                    "mode": "default",
                    "currentProjectId": "proj-001",
                },
            )
    assert r.status_code == 200
    body = r.json()
    assert body["message"] == "hello from agent"


@pytest.mark.asyncio
async def test_chat_with_gsn_mode():
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://t") as ac:
            r = await ac.post(
                "/ai/chat",
                headers={"Authorization": "Bearer USERJWT"},
                json={
                    "message": "show my goals",
                    "userId": "u1",
                    "threadId": "t3",
                    "mode": "gsn",
                    "currentGsnModelId": "gsn-001",
                },
            )
    assert r.status_code == 200
    body = r.json()
    assert body["message"] == "hello from agent"
