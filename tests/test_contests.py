import datetime as dt
import sqlite3
from contextlib import closing

import pytest

from dfs_common import contests


def _record(**overrides):
    now = dt.datetime(2024, 1, 1, 12, 0, 0)
    base = {
        "dk_id": 1,
        "sport": "GOLF",
        "name": "Contest",
        "start_date": (now - dt.timedelta(hours=1)).isoformat(sep=" "),
        "draft_group": 10,
        "total_prizes": 1000,
        "entries": 200,
        "positions_paid": None,
        "entry_fee": 25,
        "entry_count": 0,
        "max_entry_count": 1,
        "completed": 0,
        "status": None,
    }
    base.update(overrides)
    return base


def _create_table(conn):
    # dk_results owns this table; the columns match its ContestDatabase.ensure_schema.
    conn.execute(
        """
        CREATE TABLE contests (
            dk_id INTEGER PRIMARY KEY,
            sport varchar(10) NOT NULL,
            name varchar(50) NOT NULL,
            start_date datetime NOT NULL,
            draft_group INTEGER NOT NULL,
            total_prizes INTEGER NOT NULL,
            entries INTEGER NOT NULL,
            positions_paid INTEGER,
            entry_fee INTEGER NOT NULL,
            entry_count INTEGER NOT NULL,
            max_entry_count INTEGER NOT NULL,
            completed INTEGER NOT NULL DEFAULT 0,
            status TEXT,
            completed_at TEXT
        )
        """
    )


def _seed(db_path, rows):
    with closing(sqlite3.connect(db_path)) as conn:
        _create_table(conn)
        for row in rows:
            columns = ", ".join(row)
            placeholders = ", ".join(f":{column}" for column in row)
            conn.execute(f"INSERT INTO contests ({columns}) VALUES ({placeholders})", row)
        conn.commit()


class _TrackedConnection:
    def __init__(self):
        self.closed = False
        self._conn = sqlite3.connect(":memory:")

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        self.closed = True
        self._conn.close()


def test_get_live_contest_closes_connection(monkeypatch, tmp_path):
    conn = _TrackedConnection()
    _create_table(conn)
    monkeypatch.setattr(contests, "_connect", lambda _path: conn)

    assert contests.get_live_contest(tmp_path / "contests.db", sport="GOLF") is None

    assert conn.closed is True


def test_get_live_contest_closes_connection_on_error(monkeypatch, tmp_path):
    conn = _TrackedConnection()  # has no contests table
    monkeypatch.setattr(contests, "_connect", lambda _path: conn)

    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        contests.get_live_contest(tmp_path / "contests.db", sport="GOLF")

    assert conn.closed is True


def test_live_contest_prefers_status_live(tmp_path):
    db_path = tmp_path / "contests.db"
    _seed(
        db_path,
        [
            _record(dk_id=1, status=None, entry_fee=30),
            _record(
                dk_id=2,
                status="LIVE",
                entry_fee=5,
                start_date="2030-01-01 00:00:00",
            ),
        ],
    )
    row = contests.get_live_contest(db_path, sport="GOLF", entry_fee_min=25)
    assert row is not None
    assert row.dk_id == 2


def test_live_contest_falls_back_to_started_when_no_live(tmp_path):
    db_path = tmp_path / "contests.db"
    _seed(
        db_path,
        [
            _record(dk_id=3, entry_fee=10),
            _record(dk_id=4, entry_fee=5),
        ],
    )
    row = contests.get_live_contest(db_path, sport="GOLF", entry_fee_min=25)
    assert row is not None
    assert row.dk_id == 3
