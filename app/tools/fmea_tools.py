"""Hand-written FMEA tools not expressible as a single REST spec.

Includes list_fmeas (2-call owner+collaborator merge, mirroring list_projects).
"""

import asyncio
from langchain_core.tools import StructuredTool
from app.tools.http import PrincipiaClient
from app.tools.specs import ListFmeasArgs


async def _list_fmeas(client: PrincipiaClient, userId: str):
    """Merge owner-owned and collaborator-accessible FMEAs, de-duping by _id."""
    owner_url = f"/modelling/fmea/model/getbyowner/{userId}"
    collab_url = f"/modelling/fmea/model/getbycollaborator/{userId}"
    owner_resp, collab_resp = await asyncio.gather(
        client.get(owner_url), client.get(collab_url), return_exceptions=True
    )

    fmeas: dict[str, dict] = {}

    def _ingest(resp):
        if isinstance(resp, Exception):
            return
        data = resp.get("data") if isinstance(resp, dict) else None
        if isinstance(data, list):
            for f in data:
                fid = f.get("_id")
                if fid and fid not in fmeas:
                    fmeas[fid] = f
                elif fid:
                    existing = fmeas[fid]
                    if isinstance(f.get("owner"), dict) and not isinstance(
                        existing.get("owner"), dict
                    ):
                        fmeas[fid] = f

    _ingest(owner_resp)
    _ingest(collab_resp)
    return list(fmeas.values())


def make_list_fmeas_tool(client: PrincipiaClient):
    async def _call(userId: str):
        return await _list_fmeas(client, userId)

    return StructuredTool.from_function(
        coroutine=_call,
        name="list_fmeas",
        description=(
            "Lists all FMEAs owned by or shared with the current user. "
            "Returns an array."
        ),
        args_schema=ListFmeasArgs,
    )
