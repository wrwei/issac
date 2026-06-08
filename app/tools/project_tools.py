"""Hand-written project tools not expressible as a single REST spec."""

import asyncio
from langchain_core.tools import StructuredTool
from app.tools.http import PrincipiaClient
from app.tools.specs import ListProjectsArgs


async def _list_projects(client: PrincipiaClient, userId: str):
    """Merge owner-owned and collaborator-accessible projects, de-duping by _id."""
    owner_url = f"/user/project/getByOwner/{userId}"
    collab_url = f"/user/project/getByCollaborator/{userId}"
    owner_resp, collab_resp = await asyncio.gather(
        client.get(owner_url), client.get(collab_url), return_exceptions=True
    )

    projects: dict[str, dict] = {}

    def _ingest(resp):
        if isinstance(resp, Exception):
            return
        data = resp.get("data") if isinstance(resp, dict) else None
        if isinstance(data, list):
            for p in data:
                pid = p.get("_id")
                if pid and pid not in projects:
                    projects[pid] = p
                elif pid:
                    # collaborator response may have populated owner; prefer it
                    existing = projects[pid]
                    if isinstance(p.get("owner"), dict) and not isinstance(
                        existing.get("owner"), dict
                    ):
                        projects[pid] = p

    _ingest(owner_resp)
    _ingest(collab_resp)
    return list(projects.values())


def make_list_projects_tool(client: PrincipiaClient):
    """Creates a new project with the given name and optional description. Returns the created project with its ID."""

    async def _call(userId: str):
        return await _list_projects(client, userId)

    return StructuredTool.from_function(
        coroutine=_call,
        name="list_projects",
        description=(
            "Lists all projects owned by or shared with the current user. "
            "Returns an array of projects."
        ),
        args_schema=ListProjectsArgs,
    )
