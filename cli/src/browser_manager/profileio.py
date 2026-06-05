"""Profile file load + atomic write + folder resolution."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from browser_manager.models import Profile

FOLDER_CANDIDATES = (".browser-tabs.json", "browser-tabs.json", ".browser-manager.json")


def resolve(arg: str) -> Path:
    """Resolve a CLI argument to a profile file. Folders search candidates in order."""
    path = Path(arg)
    if path.is_dir():
        for name in FOLDER_CANDIDATES:
            candidate = path / name
            if candidate.is_file():
                return candidate
        looked = ", ".join(FOLDER_CANDIDATES)
        raise FileNotFoundError(f"no profile file in {path} (looked for {looked})")
    return path


def load(path: Path) -> Profile:
    return Profile.model_validate_json(path.read_text(encoding="utf-8"))


def write_atomic(path: Path, profile: Profile, *, history: bool = True) -> None:
    """Atomic write: temp + fsync + rename, with optional history backup."""
    data = json.dumps(profile.model_dump(by_alias=True), indent=2, ensure_ascii=False) + "\n"

    if history and path.exists():
        stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H-%M-%S.%fZ")
        hist_dir = path.parent / ".browser-manager" / "history"
        hist_dir.mkdir(parents=True, exist_ok=True)
        _write_bytes_atomic(hist_dir / f"{path.stem}.{stamp}{path.suffix}", path.read_bytes())

    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise

    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise
