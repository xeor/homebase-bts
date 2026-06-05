"""Config and runtime paths. XDG on Linux/macOS."""

from __future__ import annotations

import os
from pathlib import Path


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "browser-manager"


def config_file() -> Path:
    return config_dir() / "config.toml"


def state_db() -> Path:
    return config_dir() / "state.sqlite"


def sim_store() -> Path:
    """Persisted state for the local (no-browser) development backend."""
    return config_dir() / "sim-browser.json"


def host_sock() -> Path:
    """Unix socket the native host listens on for ad-hoc CLI commands."""
    return config_dir() / "host.sock"


def sync_store() -> Path:
    """Persisted host-side two-way sync targets (survive host/browser restarts)."""
    return config_dir() / "sync.json"


def log_dir() -> Path:
    return config_dir() / "logs"


def log_file() -> Path:
    return log_dir() / "browser-manager.log"


def ensure_dirs() -> None:
    config_dir().mkdir(parents=True, exist_ok=True)
    log_dir().mkdir(parents=True, exist_ok=True)
