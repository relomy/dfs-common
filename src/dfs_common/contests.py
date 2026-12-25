from __future__ import annotations

import dataclasses
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from .state import contests_db_path


@dataclasses.dataclass(frozen=True)
class ContestRow:
    dk_id: int
    sport: str
    name: str
    start_date: str
    draft_group: int
    total_prizes: int
    entries: int
    positions_paid: int | None
    entry_fee: int
    entry_count: int
    max_entry_count: int
    completed: int
    status: str | None


def _connect(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


@contextmanager
def _open_connection(db_path: Path) -> Generator[sqlite3.Connection]:
    conn = _connect(db_path)
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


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
    """Return the sport's live contest, or else one that has started.

    Reads the ``contests`` table, which dk_results defines and writes.
    """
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
