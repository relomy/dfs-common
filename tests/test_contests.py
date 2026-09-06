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


def test_init_schema_and_upsert_roundtrip(tmp_path):
    db_path = tmp_path / "contests.db"
    contests.init_schema(db_path)
    contests.upsert_contests(db_path, [_record(dk_id=101)])
    row = contests.get_live_contest(db_path, sport="GOLF")
    assert row is not None
    assert row.dk_id == 101


def test_init_schema_closes_connection(monkeypatch, tmp_path):
    real_conn = sqlite3.connect(":memory:")

    class TrackedConnection:
        closed = False

        def __getattr__(self, name):
            return getattr(real_conn, name)

        def close(self):
            self.closed = True
            real_conn.close()

    conn = TrackedConnection()
    monkeypatch.setattr(contests, "_connect", lambda _path: conn)

    contests.init_schema(tmp_path / "contests.db")

    assert conn.closed is True


def test_init_schema_closes_connection_on_error(monkeypatch, tmp_path):
    real_conn = sqlite3.connect(":memory:")

    class TrackedConnection:
        closed = False

        def __getattr__(self, name):
            return getattr(real_conn, name)

        def close(self):
            self.closed = True
            real_conn.close()

    conn = TrackedConnection()
    monkeypatch.setattr(contests, "_connect", lambda _path: conn)

    def raise_error(_conn):
        raise RuntimeError("boom")

    monkeypatch.setattr(contests, "_get_schema_version", raise_error)

    with pytest.raises(RuntimeError, match="boom"):
        contests.init_schema(tmp_path / "contests.db")

    assert conn.closed is True


def test_live_contest_prefers_status_live(tmp_path):
    db_path = tmp_path / "contests.db"
    contests.init_schema(db_path)
    contests.upsert_contests(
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
    contests.init_schema(db_path)
    contests.upsert_contests(
        db_path,
        [
            _record(dk_id=3, entry_fee=10),
            _record(dk_id=4, entry_fee=5),
        ],
    )
    row = contests.get_live_contest(db_path, sport="GOLF", entry_fee_min=25)
    assert row is not None
    assert row.dk_id == 3


def test_get_live_contests_discovers_sports(tmp_path):
    db_path = tmp_path / "contests.db"
    contests.init_schema(db_path)
    contests.upsert_contests(
        db_path,
        [
            _record(dk_id=5, sport="GOLF"),
            _record(dk_id=6, sport="NBA"),
        ],
    )
    rows = contests.get_live_contests(db_path)
    assert [row.sport for row in rows] == ["GOLF", "NBA"]


def test_init_schema_is_idempotent(tmp_path):
    db_path = tmp_path / "contests.db"
    contests.init_schema(db_path)
    contests.init_schema(db_path)  # must not raise or corrupt data
    contests.upsert_contests(db_path, [_record(dk_id=200)])
    row = contests.get_live_contest(db_path, sport="GOLF")
    assert row is not None and row.dk_id == 200


def test_init_schema_does_not_duplicate_version_rows(tmp_path):
    db_path = tmp_path / "contests.db"
    contests.init_schema(db_path)
    contests.init_schema(db_path)  # second call must skip already-applied migrations
    with closing(sqlite3.connect(db_path)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0]
    assert count == 1


def test_init_schema_applies_new_migration_on_existing_db(tmp_path):
    db_path = tmp_path / "contests.db"
    contests.init_schema(db_path)  # brings DB to v1

    applied = []

    def _migration_v2(conn: sqlite3.Connection) -> None:
        applied.append("v2")

    original = contests._MIGRATIONS[:]
    contests._MIGRATIONS.append((2, _migration_v2))
    try:
        contests.init_schema(db_path)
    finally:
        contests._MIGRATIONS[:] = original

    assert applied == ["v2"]
    with closing(sqlite3.connect(db_path)) as conn:
        version = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
    assert version == 2


def test_init_schema_migrates_legacy_table_without_updated_at(tmp_path):
    db_path = tmp_path / "contests.db"
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE contests (
                dk_id INTEGER PRIMARY KEY,
                sport TEXT NOT NULL,
                name TEXT NOT NULL,
                start_date TEXT NOT NULL,
                draft_group INTEGER NOT NULL,
                total_prizes INTEGER NOT NULL,
                entries INTEGER NOT NULL,
                positions_paid INTEGER,
                entry_fee INTEGER NOT NULL,
                entry_count INTEGER NOT NULL,
                max_entry_count INTEGER NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0,
                status TEXT
            );
            """
        )
        conn.commit()

    contests.init_schema(db_path)
    contests.upsert_contests(db_path, [_record(dk_id=777)])
    row = contests.get_live_contest(db_path, sport="GOLF")

    assert row is not None
    assert row.dk_id == 777
