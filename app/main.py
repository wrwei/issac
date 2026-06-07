"""Isaac Agent Service — FastAPI entry point.

The lifespan initialises the MongoDB checkpointer (when a MongoDB URI is
configured) and stores it on the chat router so every request can access it.

Run with:
    uvicorn app.main:app --reload --port 8083
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.routers import chat as chat_router
from app.routers.chat import router, get_model_dep  # noqa: F401 — re-exported for test overrides
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Attempt MongoDB checkpointer; fall back to in-memory if unavailable.
    try:
        from langgraph.checkpoint.mongodb import MongoDBSaver

        cm = MongoDBSaver.from_conn_string(
            settings.mongodb_uri, db_name=settings.checkpoint_db
        )
        saver = cm.__enter__()
        chat_router.router.state_checkpointer = saver
    except Exception:
        from langgraph.checkpoint.memory import MemorySaver

        chat_router.router.state_checkpointer = MemorySaver()
    try:
        yield
    finally:
        try:
            if "cm" in locals():
                cm.__exit__(None, None, None)
        except Exception:
            pass


app = FastAPI(title="Isaac Agent Service", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "issac"}


app.include_router(router)
