from langchain_core.tools import StructuredTool
from app.tools.specs import ToolSpec
from app.tools.http import PrincipiaClient


def make_rest_tool(spec: ToolSpec, client: PrincipiaClient):
    """Build a LangChain StructuredTool from a ToolSpec + PrincipiaClient."""

    async def _call(**kwargs):
        path = spec.path_template
        for p in spec.path_params:
            path = path.replace("{" + p + "}", str(kwargs.pop(p)))
        method = spec.method.upper()

        # filter out None values from query params for GET requests
        if method == "GET":
            params = {k: v for k, v in kwargs.items() if v is not None}
            return await client.get(path, params=params or None)
        if method == "DELETE":
            body = {k: v for k, v in kwargs.items() if v is not None}
            return await client.delete(path, json=body or None)
        if method == "PUT":
            body = {k: v for k, v in kwargs.items() if v is not None}
            return await client.put(path, json=body)
        if method == "PATCH":
            body = {k: v for k, v in kwargs.items() if v is not None}
            return await client.post(path, json=body)
        return await client.post(path, json=kwargs)

    return StructuredTool.from_function(
        coroutine=_call,
        name=spec.name,
        description=spec.description,
        args_schema=spec.args_model,
    )
