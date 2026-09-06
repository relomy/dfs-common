from __future__ import annotations

import dataclasses
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Optional

from .state import contests_db_path

_UNSET = object()


@dataclasses.dataclass(frozen=True)
class ContestRow:
    dk_id: int
    sport: str
    name: str
    start_date: str
    draft_group: int
    total_prizes: int
    entries: int
    positions_paid: Optional[int]
    entry_fee: int
    entry_count: int
    max_entry_count: int
    completed: int
    status: Optional[str]


def _connect(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


@contextmanager
def _open_connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = _connect(db_path)
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def _migration_v1(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS contests (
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
            status TEXT,
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
        """
    )
    # Handle legacy tables created before updated_at was added.
    # ALTER TABLE is DDL and auto-commits in Python's sqlite3; that's fine —
    # _set_schema_version's DELETE+INSERT follow in the same implicit DML transaction.
    columns = {
        row[1] for row in conn.execute("PRAGMA table_info(contests)").fetchall() if len(row) > 1
    }
    if "updated_at" not in columns:
        conn.execute("ALTER TABLE contests ADD COLUMN updated_at TEXT")
    conn.execute(
        "UPDATE contests SET updated_at=datetime('now', 'localtime') WHERE updated_at IS NULL"
    )


_MIGRATIONS: list[tuple[int, Callable[[sqlite3.Connection], None]]] = [
    (1, _migration_v1),
]


def _get_schema_version(conn: sqlite3.Connection) -> int:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
    row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
    return row[0] if row[0] is not None else 0


def _set_schema_version(conn: sqlite3.Connection, version: int) -> None:
    conn.execute("DELETE FROM schema_version")
    conn.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))


def init_schema(db_path: Path | None = None) -> Path:
    path = db_path or contests_db_path()
    with _open_connection(path) as conn:
        current = _get_schema_version(conn)
        for version, run in sorted(_MIGRATIONS, key=lambda m: m[0]):
            if version > current:
                run(conn)
                _set_schema_version(conn, version)
        conn.commit()
    return path


def upsert_contests(db_path: Path | None, rows: Iterable[dict]) -> None:
    path = init_schema(db_path)
    columns = [
        "dk_id",
        "sport",
        "name",
        "start_date",
        "draft_group",
        "total_prizes",
        "entries",
        "positions_paid",
        "entry_fee",
        "entry_count",
        "max_entry_count",
        "completed",
        "status",
    ]
    placeholders = ",".join("?" for _ in columns)
    assignments = ", ".join(f"{col}=excluded.{col}" for col in columns if col != "dk_id")
    sql = (
        f"INSERT INTO contests ({', '.join(columns)}, updated_at) "
        f"VALUES ({placeholders}, datetime('now', 'localtime')) "
        f"ON CONFLICT(dk_id) DO UPDATE SET {assignments}, "
        "updated_at=datetime('now', 'localtime')"
    )
    with _open_connection(path) as conn:
        for row in rows:
            missing = [col for col in columns if col not in row]
            if missing:
                missing_str = ", ".join(sorted(missing))
                raise ValueError(f"contest row missing fields: {missing_str}")
            values = [row[col] for col in columns]
            conn.execute(sql, values)
        conn.commit()


def update_contest_status(
    db_path: Path | None,
    *,
    dk_id: int,
    positions_paid: int | None | object = _UNSET,
    status: str | None | object = _UNSET,
    completed: int | object = _UNSET,
) -> int:
    path = init_schema(db_path)
    fields: dict[str, object] = {}
    if positions_paid is not _UNSET:
        fields["positions_paid"] = positions_paid
    if status is not _UNSET:
        fields["status"] = status
    if completed is not _UNSET:
        fields["completed"] = completed
    if not fields:
        return 0
    set_clause = ", ".join(f"{col}=?" for col in fields)
    values = list(fields.values()) + [dk_id]
    with _open_connection(path) as conn:
        cur = conn.execute(
            f"UPDATE contests SET {set_clause}, "
            "updated_at=datetime('now', 'localtime') WHERE dk_id=?",
            values,
        )
        conn.commit()
        return cur.rowcount


def _row_to_dataclass(row: tuple) -> ContestRow:
    return ContestRow(*row)


def _select_with_entry_fee(
    conn: sqlite3.Connection,
    base_sql: str,
    params: list,
    entry_fee_min: int,
) -> tuple | None:
    order = " ORDER BY entry_fee DESC, entries DESC, start_date DESC, dk_id DESC LIMIT 1"
    row = conn.execute(
        base_sql + " AND entry_fee >= ?" + order, params + [entry_fee_min]
    ).fetchone()
    if row:
        return row
    if entry_fee_min > 0:
        return conn.execute(
            base_sql + " AND entry_fee < ?" + order, params + [entry_fee_min]
        ).fetchone()
    return None


def get_live_contest(
    db_path: Path | None,
    *,
    sport: str,
    entry_fee_min: int | None = None,
    keyword: str = "%",
) -> ContestRow | None:
    path = db_path or contests_db_path()
    min_fee = entry_fee_min or 0
    with _open_connection(path) as conn:
        base = (
            "SELECT dk_id, sport, name, start_date, draft_group, total_prizes, entries, "
            "positions_paid, entry_fee, entry_count, max_entry_count, completed, status "
            "FROM contests WHERE sport=? AND name LIKE ? AND completed=0"
        )
        live_row = _select_with_entry_fee(
            conn, base + " AND status='LIVE'", [sport, keyword], min_fee
        )
        if live_row:
            return _row_to_dataclass(live_row)
        started_row = _select_with_entry_fee(
            conn,
            base + " AND start_date <= datetime('now', 'localtime')",
            [sport, keyword],
            min_fee,
        )
        return _row_to_dataclass(started_row) if started_row else None


def get_live_contests(
    db_path: Path | None,
    *,
    sports: Iterable[str] | None = None,
    entry_fee_min: int | None = None,
    keyword: str = "%",
) -> list[ContestRow]:
    path = db_path or contests_db_path()
    min_fee = entry_fee_min or 0
    with _open_connection(path) as conn:
        if sports is None:
            rows = conn.execute(
                "SELECT DISTINCT sport FROM contests WHERE name LIKE ? AND completed=0",
                (keyword,),
            ).fetchall()
            sport_list = [row[0] for row in rows]
        else:
            sport_list = list(sports)
    results: list[ContestRow] = []
    for sport in sorted(sport_list):
        row = get_live_contest(path, sport=sport, entry_fee_min=min_fee, keyword=keyword)
        if row:
            results.append(row)
    return results
