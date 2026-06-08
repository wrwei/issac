from app.models.schemas import ChatRequest, ChatResponse, ToolResult


def test_chat_request_defaults():
    req = ChatRequest(message="hi", userId="u1", threadId="t1", mode="gsn")
    assert req.conversationHistory == []
    assert req.currentGsnModelId is None


def test_chat_response_roundtrip():
    resp = ChatResponse(message="ok", threadId="t1", toolResults=[], usage={})
    d = resp.model_dump()
    assert d["threadId"] == "t1"


def test_tool_result():
    tr = ToolResult(toolName="echo", toolInput={"x": "hi"}, toolResult={"echoed": "hi"})
    assert tr.model_dump()["toolName"] == "echo"
