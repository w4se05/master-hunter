import pytest

from fullride import ask, config


@pytest.fixture(autouse=True)
def own_data(tmp_path, monkeypatch):
    """Every test gets an empty database, and no test can reach the real AI engine."""
    monkeypatch.setattr(config, "DATA", tmp_path)

    def blocked():
        raise AssertionError("a test tried to call the real CLI")
    monkeypatch.setattr(ask, "_command", blocked)
    for name in ("AI_URL", "AI_MODEL", "AI_KEY", "SEARCH_URL", "SEARCH_KEY"):  # not this computer's own settings
        monkeypatch.setattr(config, name, "")
    monkeypatch.setattr(ask, "online", lambda: True)
    ask.reset()
    yield
    ask.reset()
