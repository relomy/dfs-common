import json

import pytest

from dfs_common import config


def test_load_json_config_missing_returns_empty(tmp_path):
    assert config.load_json_config(tmp_path / "missing.json") == {}


def test_load_json_config_reads_dict(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"spreadsheet_id": "abc"}), encoding="utf-8")
    assert config.load_json_config(path) == {"spreadsheet_id": "abc"}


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

