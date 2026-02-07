from __future__ import annotations

import logging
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
    logging.getLogger(__name__).info("DFS_STATE_DIR resolved to %s", path)
    return path


def contests_db_path() -> Path:
    """Return the shared contests DB path inside DFS_STATE_DIR."""
    path = require_state_dir() / "contests.db"
    logging.getLogger(__name__).info("Contests DB path is %s", path)
    return path
