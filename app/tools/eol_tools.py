"""EOL execution tools for SysML and GSN models.

run_eol_sysml / run_eol_gsn → POST /ai/eol (Node proxy → Java Epsilon).
"""

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from app.tools.http import PrincipiaClient


class EolSysmlArgs(BaseModel):
    eolScript: str = Field(description="EOL program to run against the SysML model")
    sysmlModelId: str | None = Field(
        default=None, description="Scope to this SysML model id"
    )


class EolGsnArgs(BaseModel):
    eolScript: str = Field(description="EOL program to run against the GSN model")
    gsnModelId: str | None = Field(
        default=None, description="Scope to this GSN model id"
    )


def make_eol_tools(client: PrincipiaClient):
    async def _sysml(eolScript: str, sysmlModelId: str | None = None):
        return await client.post(
            "/ai/eol",
            {
                "language": "eol",
                "program": eolScript,
                "sysmlModelId": sysmlModelId,
            },
        )

    async def _gsn(eolScript: str, gsnModelId: str | None = None):
        return await client.post(
            "/ai/eol",
            {
                "language": "eol",
                "program": eolScript,
                "gsnModelId": gsnModelId,
            },
        )

    sysml = StructuredTool.from_function(
        coroutine=_sysml,
        name="run_eol_sysml",
        description=(
            "Executes an EOL (Epsilon Object Language) script against the current "
            "SysML v2 model in MongoDB. Use this to query, create, modify, or delete "
            "SysML model elements. The script output (from println statements) is "
            "returned. Changes are persisted to MongoDB after execution."
        ),
        args_schema=EolSysmlArgs,
    )
    gsn = StructuredTool.from_function(
        coroutine=_gsn,
        name="run_eol_gsn",
        description=(
            "Executes an EOL (Epsilon Object Language) script against the current "
            "GSN (Goal Structuring Notation) model in MongoDB. Use this to query, "
            "create, modify, or delete GSN/SACM elements. The script output (from "
            "println statements) is returned. Changes are persisted to MongoDB after "
            "execution."
        ),
        args_schema=EolGsnArgs,
    )
    return sysml, gsn
