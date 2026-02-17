"""Shared logging configuration for DFS scripts and services."""

from __future__ import annotations

import logging
import os

_HANDLER_MARKER = "_dfs_common_configured_handler"


def _resolve_level(default: str = "DEBUG") -> int:
    level_name = os.getenv("LOG_LEVEL", default).upper()
    return getattr(logging, level_name, logging.DEBUG)


def configure_logging(*, logger: logging.Logger | None = None) -> logging.Logger:
    """Configure application logging with idempotent handler setup."""
    target = logger or logging.getLogger()
    target.setLevel(_resolve_level())

    for handler in target.handlers:
        if getattr(handler, _HANDLER_MARKER, False):
            return target

    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    setattr(handler, _HANDLER_MARKER, True)
    target.addHandler(handler)
    return target
