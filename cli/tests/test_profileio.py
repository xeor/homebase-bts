from browser_manager.models import Profile
from browser_manager.profileio import write_atomic


def _profile(url: str) -> Profile:
    return Profile.model_validate({"schema": 1, "id": "x", "tabs": [{"url": url}]})


def test_write_atomic_keeps_distinct_history_entries(tmp_path):
    path = tmp_path / "profile.json"

    write_atomic(path, _profile("https://example.com/1"))
    write_atomic(path, _profile("https://example.com/2"))
    write_atomic(path, _profile("https://example.com/3"))

    history = sorted((tmp_path / ".browser-manager" / "history").glob("profile.*.json"))
    assert len(history) == 2
    assert len({p.name for p in history}) == 2
