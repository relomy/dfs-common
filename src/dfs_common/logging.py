"""Shared logging configuration for DFS scripts and services."""

from __future__ import annotations

import logging
import os

_HANDLER_MARKER = "_dfs_common_configured_handler"
NOISY_LIBRARY_LOGGERS = ("googleapiclient.discovery", "urllib3")


def _resolve_level(default: str = "DEBUG") -> int:
    level_name = os.getenv("LOG_LEVEL", default).upper()
    return getattr(logging, level_name, logging.DEBUG)


def _configure_library_log_levels() -> None:
    for logger_name in NOISY_LIBRARY_LOGGERS:
        logging.getLogger(logger_name).setLevel(logging.INFO)


def configure_logging(*, logger: logging.Logger | None = None) -> logging.Logger:
    """Configure application logging with idempotent handler setup."""
    target = logger or logging.getLogger()
    for handler in target.handlers:
        if getattr(handler, _HANDLER_MARKER, False):
            target.setLevel(_resolve_level())
            _configure_library_log_levels()
            return target

    if not target.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
        setattr(handler, _HANDLER_MARKER, True)
        target.addHandler(handler)

    target.setLevel(_resolve_level())
    _configure_library_log_levels()
    return target
