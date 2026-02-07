from __future__ import annotations

import os
from pathlib import Path

_STATE_DIR_ENV = "DFS_STATE_DIR"


def require_state_dir() -> Path:
    """Return the configured state directory or raise if missing."""
    raw = os.getenv(_STATE_DIR_ENV)
    if not raw:
        raise RuntimeError(f"{_STATE_DIR_ENV} is not set")
    path = Path(raw).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def contests_db_path() -> Path:
    """Return the shared contests sqlite path inside DFS_STATE_DIR."""
    return require_state_dir() / "contests.sqlite"
