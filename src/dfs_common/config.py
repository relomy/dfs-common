"""Shared config helpers with env override precedence."""

from __future__ import annotations

import dataclasses
import json
import os
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


def load_json_config(path: str | os.PathLike[str] = "config.json") -> dict[str, Any]:
    """Load config JSON if present, else return empty dict."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        return {}
    with cfg_path.open("r", encoding="utf-8") as fp:
        data = json.load(fp)
    if not isinstance(data, dict):
        raise TypeError(f"Config file must be a JSON object: {cfg_path}")
    return data


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "on"}


def parse_int(value: Any) -> int:
    return int(str(value).strip())


def _lookup_setting(
    *, name: str, env_name: str | None, config: dict[str, Any], default: Any
) -> Any:
    """Return the first present value from env, then config, then default."""
    sentinel = object()
    value: Any = sentinel
    if env_name:
        raw = os.getenv(env_name)
        if raw is not None and raw != "":
            value = raw
    if value is sentinel and name in config:
        value = config[name]
    if value is sentinel:
        value = default
    return value


def resolve_setting(
    *,
    name: str,
    env_name: str | None,
    config: dict[str, Any],
    default: Any = None,
    required: bool = False,
    parser: Callable[[Any], Any] | None = None,
) -> Any:
    """Resolve setting using env > config > default precedence."""
    value = _lookup_setting(name=name, env_name=env_name, config=config, default=default)
    if required and (value is None or value == ""):
        key_hint = f"{name}" + (f" / {env_name}" if env_name else "")
        raise RuntimeError(f"Missing required config value: {key_hint}")
    if parser is not None and value is not None:
        return parser(value)
    return value


def resolve_settings[T: DataclassInstance](cls: type[T], config: dict[str, Any] | None = None) -> T:
    """Resolve a frozen dataclass from env > config > field-default precedence.

    Each field's metadata may contain:
      env: str | None    – environment variable name
      required: bool     – raise if value is missing (default False)
      parser: Callable   – applied after resolution (e.g. parse_bool, parse_int)
    """
    cfg = config or {}
    kwargs: dict[str, Any] = {}
    for f in dataclasses.fields(cls):
        meta = f.metadata
        default = None if f.default is dataclasses.MISSING else f.default
        kwargs[f.name] = resolve_setting(
            name=f.name,
            env_name=meta.get("env"),
            config=cfg,
            default=default,
            required=meta.get("required", False),
            parser=meta.get("parser"),
        )
    return cls(**kwargs)


_DEPRECATION_MSG = (
    "{name}() is deprecated — declare your own frozen dataclass with field metadata "
    "and call resolve_settings() instead."
)


@dataclass(frozen=True)
class ReadDataGolfSettings:
    spreadsheet_id: str | None
    dfs_state_dir: str | None
    dg_use_contest_state: bool
    dg_save_api: bool


def resolve_read_datagolf_settings(
    config: dict[str, Any] | None = None,
) -> ReadDataGolfSettings:
    warnings.warn(
        _DEPRECATION_MSG.format(name="resolve_read_datagolf_settings"),
        DeprecationWarning,
        stacklevel=2,
    )
    cfg = config or {}
    return ReadDataGolfSettings(
        spreadsheet_id=resolve_setting(
            name="spreadsheet_id", env_name="SPREADSHEET_ID", config=cfg
        ),
        dfs_state_dir=resolve_setting(name="dfs_state_dir", env_name="DFS_STATE_DIR", config=cfg),
        dg_use_contest_state=resolve_setting(
            name="dg_use_contest_state",
            env_name="DG_USE_CONTEST_STATE",
            config=cfg,
            default=False,
            parser=parse_bool,
        ),
        dg_save_api=resolve_setting(
            name="dg_save_api",
            env_name="DG_SAVE_API",
            config=cfg,
            default=False,
            parser=parse_bool,
        ),
    )


@dataclass(frozen=True)
class DkResultsSettings:
    spreadsheet_id: str | None
    dfs_state_dir: str | None
    sheet_gids_file: str
    discord_notifications_enabled: bool
    contest_warning_minutes: int


def resolve_dk_results_settings(
    config: dict[str, Any] | None = None,
) -> DkResultsSettings:
    warnings.warn(
        _DEPRECATION_MSG.format(name="resolve_dk_results_settings"),
        DeprecationWarning,
        stacklevel=2,
    )
    cfg = config or {}
    return DkResultsSettings(
        spreadsheet_id=resolve_setting(
            name="spreadsheet_id", env_name="SPREADSHEET_ID", config=cfg
        ),
        dfs_state_dir=resolve_setting(name="dfs_state_dir", env_name="DFS_STATE_DIR", config=cfg),
        sheet_gids_file=resolve_setting(
            name="sheet_gids_file",
            env_name="SHEET_GIDS_FILE",
            config=cfg,
            default="sheet_gids.yaml",
        ),
        discord_notifications_enabled=resolve_setting(
            name="discord_notifications_enabled",
            env_name="DISCORD_NOTIFICATIONS_ENABLED",
            config=cfg,
            default=True,
            parser=parse_bool,
        ),
        contest_warning_minutes=resolve_setting(
            name="contest_warning_minutes",
            env_name="CONTEST_WARNING_MINUTES",
            config=cfg,
            default=25,
            parser=parse_int,
        ),
    )


@dataclass(frozen=True)
class NbaSheetSettings:
    etr_username: str
    etr_password: str
    flabs_username: str
    flabs_password: str
    spreadsheet_id: str
    discord_webhook: str
    send_notifications: bool


def resolve_nba_sheet_settings(
    config: dict[str, Any] | None = None,
) -> NbaSheetSettings:
    warnings.warn(
        _DEPRECATION_MSG.format(name="resolve_nba_sheet_settings"), DeprecationWarning, stacklevel=2
    )
    cfg = config or {}
    return NbaSheetSettings(
        etr_username=resolve_setting(
            name="etr_username",
            env_name="ETR_USERNAME",
            config=cfg,
            required=True,
        ),
        etr_password=resolve_setting(
            name="etr_password",
            env_name="ETR_PASSWORD",
            config=cfg,
            required=True,
        ),
        flabs_username=resolve_setting(
            name="flabs_username",
            env_name="FLABS_USERNAME",
            config=cfg,
            required=True,
        ),
        flabs_password=resolve_setting(
            name="flabs_password",
            env_name="FLABS_PASSWORD",
            config=cfg,
            required=True,
        ),
        spreadsheet_id=resolve_setting(
            name="spreadsheet_id",
            env_name="SPREADSHEET_ID",
            config=cfg,
            required=True,
        ),
        discord_webhook=resolve_setting(
            name="discord_webhook",
            env_name="DISCORD_WEBHOOK",
            config=cfg,
            required=True,
        ),
        send_notifications=resolve_setting(
            name="send_notifications",
            env_name="SEND_NOTIFICATIONS",
            config=cfg,
            default=True,
            parser=parse_bool,
        ),
    )
