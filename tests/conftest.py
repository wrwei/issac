import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "live_llm: tests that require a live DeepSeek API key"
    )


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"
