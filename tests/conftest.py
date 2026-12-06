import pytest


@pytest.fixture(autouse=True)
def _no_real_keys_or_models(monkeypatch):
    """Tests never see a real key or model override from the developer's shell.

    Every network call in the suite goes through a fake transport; this makes sure
    a stray XAI_API_KEY in the environment can't turn a test into a paid call.
    """
    for name in ("XAI_API_KEY", "OFFLOAD_GROK_MODEL", "OFFLOAD_LOCAL_URL", "OFFLOAD_LOCAL_MODEL"):
        monkeypatch.delenv(name, raising=False)
    for name in ("KB_DIR", "KB_AGENT", "KB_OWNER"):
        monkeypatch.delenv(name, raising=False)
