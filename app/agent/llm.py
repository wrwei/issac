from langchain_openai import ChatOpenAI
from app.config import settings


def build_llm():
    return ChatOpenAI(
        model=settings.model_name,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        max_tokens=4096,
        temperature=0,
    )
