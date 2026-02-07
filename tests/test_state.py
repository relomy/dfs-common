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
    assert state.contests_db_path() == tmp_path / "contests.sqlite"
