import json
from dataclasses import dataclass
from dataclasses import field as dc_field

import pytest

from dfs_common import config


@dataclass(frozen=True)
class _SampleSettings:
    spreadsheet_id: str | None = dc_field(default=None, metadata={"env": "SPREADSHEET_ID"})
    enabled: bool = dc_field(
        default=True, metadata={"env": "SAMPLE_ENABLED", "parser": config.parse_bool}
    )


@dataclass(frozen=True)
class _RequiredSettings:
    api_key: str = dc_field(metadata={"env": "REQUIRED_KEY", "required": True})


def test_load_json_config_missing_returns_empty(tmp_path):
    assert config.load_json_config(tmp_path / "missing.json") == {}


def test_load_json_config_reads_dict(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"spreadsheet_id": "abc"}), encoding="utf-8")
    assert config.load_json_config(path) == {"spreadsheet_id": "abc"}


def test_load_json_config_rejects_non_object(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
    with pytest.raises(TypeError):
        config.load_json_config(path)


def test_resolve_setting_prefers_env_over_config(monkeypatch):
    monkeypatch.setenv("SPREADSHEET_ID", "env-sheet")
    value = config.resolve_setting(
        name="spreadsheet_id",
        env_name="SPREADSHEET_ID",
        config={"spreadsheet_id": "cfg-sheet"},
    )
    assert value == "env-sheet"


def test_resolve_setting_uses_config_then_default(monkeypatch):
    monkeypatch.delenv("SPREADSHEET_ID", raising=False)
    assert (
        config.resolve_setting(
            name="spreadsheet_id",
            env_name="SPREADSHEET_ID",
            config={"spreadsheet_id": "cfg-sheet"},
            default="fallback",
        )
        == "cfg-sheet"
    )
    assert (
        config.resolve_setting(
            name="spreadsheet_id",
            env_name="SPREADSHEET_ID",
            config={},
            default="fallback",
        )
        == "fallback"
    )


def test_resolve_setting_required_raises():
    with pytest.raises(RuntimeError, match="Missing required config value"):
        config.resolve_setting(name="x", env_name="X", config={}, required=True)


def test_resolve_read_datagolf_settings_parses_bool(monkeypatch):
    monkeypatch.setenv("DG_USE_CONTEST_STATE", "1")
    monkeypatch.setenv("DFS_STATE_DIR", "/tmp/state")
    settings = config.resolve_read_datagolf_settings({"spreadsheet_id": "cfg"})
    assert settings.dg_use_contest_state is True
    assert settings.dfs_state_dir == "/tmp/state"
    assert settings.spreadsheet_id == "cfg"


def test_resolve_dk_results_settings_parses_types(monkeypatch):
    monkeypatch.setenv("DISCORD_NOTIFICATIONS_ENABLED", "false")
    monkeypatch.setenv("CONTEST_WARNING_MINUTES", "17")
    settings = config.resolve_dk_results_settings({})
    assert settings.discord_notifications_enabled is False
    assert settings.contest_warning_minutes == 17


def test_resolve_nba_sheet_settings_requires_values(monkeypatch):
    monkeypatch.delenv("ETR_USERNAME", raising=False)
    with pytest.raises(RuntimeError, match="etr_username"):
        config.resolve_nba_sheet_settings({})


# resolve_settings() — new generic interface


def test_resolve_settings_env_overrides_config(monkeypatch):
    monkeypatch.setenv("SPREADSHEET_ID", "env-sheet")
    settings = config.resolve_settings(_SampleSettings, {"spreadsheet_id": "cfg-sheet"})
    assert settings.spreadsheet_id == "env-sheet"


def test_resolve_settings_config_overrides_default(monkeypatch):
    monkeypatch.delenv("SPREADSHEET_ID", raising=False)
    settings = config.resolve_settings(_SampleSettings, {"spreadsheet_id": "cfg-sheet"})
    assert settings.spreadsheet_id == "cfg-sheet"


def test_resolve_settings_falls_back_to_field_default(monkeypatch):
    monkeypatch.delenv("SAMPLE_ENABLED", raising=False)
    settings = config.resolve_settings(_SampleSettings, {})
    assert settings.enabled is True


def test_resolve_settings_applies_parser(monkeypatch):
    monkeypatch.setenv("SAMPLE_ENABLED", "0")
    settings = config.resolve_settings(_SampleSettings, {})
    assert settings.enabled is False


def test_resolve_settings_required_field_raises(monkeypatch):
    monkeypatch.delenv("REQUIRED_KEY", raising=False)
    with pytest.raises(RuntimeError, match="api_key"):
        config.resolve_settings(_RequiredSettings, {})


def test_resolve_settings_omitting_config_uses_defaults(monkeypatch):
    monkeypatch.delenv("SPREADSHEET_ID", raising=False)
    monkeypatch.delenv("SAMPLE_ENABLED", raising=False)
    settings = config.resolve_settings(_SampleSettings)
    assert settings.spreadsheet_id is None
    assert settings.enabled is True


# deprecated resolver functions emit DeprecationWarning


def test_deprecated_resolver_emits_warning(monkeypatch):
    monkeypatch.delenv("SPREADSHEET_ID", raising=False)
    with pytest.warns(DeprecationWarning, match="resolve_settings"):
        config.resolve_read_datagolf_settings({})
