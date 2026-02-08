import logging

import pytest

from dfs_common import state


def test_require_state_dir_missing_raises(monkeypatch):
    monkeypatch.delenv("DFS_STATE_DIR", raising=False)
    with pytest.raises(RuntimeError, match="DFS_STATE_DIR"):
        state.require_state_dir()


def test_require_state_dir_returns_path(tmp_path, monkeypatch):
    monkeypatch.setenv("DFS_STATE_DIR", str(tmp_path))
    assert state.require_state_dir() == tmp_path


def test_contests_db_path_joins_state_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DFS_STATE_DIR", str(tmp_path))
    assert state.contests_db_path() == tmp_path / "contests.db"


def test_state_logs_db_path_once(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("DFS_STATE_DIR", str(tmp_path))
    caplog.set_level(logging.INFO)
    path = state.contests_db_path()
    assert "Contests DB path is" in caplog.text
    assert str(path) in caplog.text
    assert "DFS_STATE_DIR resolved to" not in caplog.text
