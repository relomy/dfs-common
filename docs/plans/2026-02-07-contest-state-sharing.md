# Contest State Sharing Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a shared, stable contest state store in `dfs_common`, then integrate `dk_results` (writer) and `read_datagolf` (reader) with tests and minimal coupling.

**Architecture:** `dfs_common.state` enforces `DFS_STATE_DIR` and resolves a shared SQLite file path. `dfs_common.contests` owns schema init/upgrade, upserts, and “live contest” queries that prefer `status='LIVE'` when available, otherwise fall back to started+not-completed. `dk_results` writes/updates contests via `dfs_common.contests`, and uses the shared DB path for reads; `read_datagolf` adds an optional, explicit read path to fetch a live contest for GOLF without changing default behavior.

**Tech Stack:** Python 3.9+, sqlite3 (stdlib), pytest, uv

---

### Task 1: Add `dfs_common.state` with enforced `DFS_STATE_DIR`

**Files:**
- Create: `src/dfs_common/state.py`
- Create: `tests/test_state.py`
- Modify: `src/dfs_common/__init__.py`

**Step 1: Write the failing tests**

```python
# tests/test_state.py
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
```

**Step 2: Run the tests to see them fail**

Run: `uv run pytest tests/test_state.py -v`
Expected: FAIL with `ModuleNotFoundError` or `AttributeError` for `dfs_common.state`

**Step 3: Implement `dfs_common.state`**

```python
# src/dfs_common/state.py
from __future__ import annotations

import os
from pathlib import Path

_STATE_DIR_ENV = "DFS_STATE_DIR"


def require_state_dir() -> Path:
    """Return the configured state directory or raise if missing."""
    raw = os.getenv(_STATE_DIR_ENV)
    if not raw:
        raise RuntimeError(f"{_STATE_DIR_ENV} is not set")
    path = Path(raw).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def contests_db_path() -> Path:
    """Return the shared contests sqlite path inside DFS_STATE_DIR."""
    return require_state_dir() / "contests.sqlite"
```

**Step 4: Export the module**

```python
# src/dfs_common/__init__.py
from . import state  # re-export
```

**Step 5: Re-run tests**

Run: `uv run pytest tests/test_state.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add src/dfs_common/state.py src/dfs_common/__init__.py tests/test_state.py
git commit -m "feat: add dfs_common state path resolution"
```

---

### Task 2: Add `dfs_common.contests` schema + read/write API

**Files:**
- Create: `src/dfs_common/contests.py`
- Create: `tests/test_contests.py`
- Modify: `src/dfs_common/__init__.py`

**Step 1: Write the failing tests**

```python
# tests/test_contests.py
import datetime as dt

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
    db_path = tmp_path / "contests.sqlite"
    contests.init_schema(db_path)
    contests.upsert_contests(db_path, [_record(dk_id=101)])
    row = contests.get_live_contest(db_path, sport="GOLF")
    assert row is not None
    assert row.dk_id == 101


def test_live_contest_prefers_status_live(tmp_path):
    db_path = tmp_path / "contests.sqlite"
    contests.init_schema(db_path)
    contests.upsert_contests(
        db_path,
        [
            _record(dk_id=1, status=None),
            _record(dk_id=2, status="LIVE", start_date="2030-01-01 00:00:00"),
        ],
    )
    row = contests.get_live_contest(db_path, sport="GOLF")
    assert row.dk_id == 2


def test_live_contest_fallbacks_to_started(tmp_path):
    db_path = tmp_path / "contests.sqlite"
    contests.init_schema(db_path)
    contests.upsert_contests(db_path, [_record(dk_id=3, status=None)])
    row = contests.get_live_contest(db_path, sport="GOLF")
    assert row.dk_id == 3


def test_live_contest_filters_by_entry_fee(tmp_path):
    db_path = tmp_path / "contests.sqlite"
    contests.init_schema(db_path)
    contests.upsert_contests(
        db_path,
        [
            _record(dk_id=4, entry_fee=5),
            _record(dk_id=5, entry_fee=30),
        ],
    )
    row = contests.get_live_contest(db_path, sport="GOLF", entry_fee_min=25)
    assert row.dk_id == 5
```

**Step 2: Run the tests to see them fail**

Run: `uv run pytest tests/test_contests.py -v`
Expected: FAIL with `ModuleNotFoundError` for `dfs_common.contests`

**Step 3: Implement `dfs_common.contests`**

```python
# src/dfs_common/contests.py
from __future__ import annotations

import dataclasses
import datetime as dt
import sqlite3
from pathlib import Path
from typing import Iterable, Optional

from .state import contests_db_path

_SCHEMA_VERSION = 1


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


def init_schema(db_path: Path | None = None) -> Path:
    path = db_path or contests_db_path()
    with _connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_version (
                version INTEGER NOT NULL
            );
            """
        )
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
            );
            """
        )
        row = conn.execute("SELECT version FROM schema_version").fetchone()
        if row is None:
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (_SCHEMA_VERSION,))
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
    assignments = ", ".join(
        f"{col}=excluded.{col}" for col in columns if col != "dk_id"
    )
    sql = (
        f"INSERT INTO contests ({', '.join(columns)}) "
        f"VALUES ({placeholders}) "
        f"ON CONFLICT(dk_id) DO UPDATE SET {assignments}, "
        "updated_at=datetime('now', 'localtime')"
    )
    with _connect(path) as conn:
        for row in rows:
            values = [row.get(col) for col in columns]
            conn.execute(sql, values)
        conn.commit()


def _row_to_dataclass(row: tuple) -> ContestRow:
    return ContestRow(*row)


def get_live_contest(
    db_path: Path | None,
    *,
    sport: str,
    entry_fee_min: int | None = None,
    keyword: str = "%",
) -> ContestRow | None:
    path = db_path or contests_db_path()
    entry_fee_min = entry_fee_min or 0
    with _connect(path) as conn:
        base = (
            "SELECT dk_id, sport, name, start_date, draft_group, total_prizes, entries, "
            "positions_paid, entry_fee, entry_count, max_entry_count, completed, status "
            "FROM contests WHERE sport=? AND name LIKE ? AND completed=0 "
        )
        order = " ORDER BY entry_fee DESC, entries DESC, start_date DESC, dk_id DESC LIMIT 1"
        live = conn.execute(
            base + " AND status='LIVE' AND entry_fee >= ?" + order,
            (sport, keyword, entry_fee_min),
        ).fetchone()
        if live:
            return _row_to_dataclass(live)
        fallback = conn.execute(
            base + " AND start_date <= datetime('now', 'localtime') AND entry_fee >= ?" + order,
            (sport, keyword, entry_fee_min),
        ).fetchone()
        return _row_to_dataclass(fallback) if fallback else None


def get_live_contests(
    db_path: Path | None,
    *,
    sports: Iterable[str] | None = None,
    entry_fee_min: int | None = None,
    keyword: str = "%",
) -> list[ContestRow]:
    path = db_path or contests_db_path()
    entry_fee_min = entry_fee_min or 0
    with _connect(path) as conn:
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
        row = get_live_contest(
            path, sport=sport, entry_fee_min=entry_fee_min, keyword=keyword
        )
        if row:
            results.append(row)
    return results
```

**Step 4: Export the module**

```python
# src/dfs_common/__init__.py
from . import contests  # re-export
```

**Step 5: Re-run tests**

Run: `uv run pytest tests/test_contests.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add src/dfs_common/contests.py src/dfs_common/__init__.py tests/test_contests.py
git commit -m "feat: add shared contests storage"
```

---

### Task 3: Integrate `dk_results` writer with `dfs_common.contests`

**Worktree:** create in `dk_results/.worktrees/contest-state` using `using-git-worktrees`

**Files:**
- Create: `dk_results/contests_state.py`
- Modify: `dk_results/find_new_double_ups.py`
- Modify: `dk_results/update_contests.py`
- Modify: `dk_results/db_main.py`
- Modify: `dk_results/bot/discord_bot.py`
- Modify: `dk_results/classes/dklineup.py`
- Create: `dk_results/tests/test_contests_state.py`

**Step 1: Write failing tests**

```python
# dk_results/tests/test_contests_state.py
import datetime as dt

import pytest

from classes.contest import Contest
from classes.contestdatabase import ContestDatabase
import contests_state


def _payload(dk_id: int):
    return {
        "sd": "1700000000000",
        "n": "Contest",
        "id": dk_id,
        "dg": 1,
        "po": 1000,
        "m": 200,
        "a": 25,
        "ec": 0,
        "mec": 1,
        "attr": {},
        "gameType": "Classic",
        "gameTypeId": 1,
    }


def test_contests_state_writes_shared_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DFS_STATE_DIR", str(tmp_path))
    contest = Contest(_payload(101), "GOLF")
    contests_state.upsert_contests([contest])

    db = ContestDatabase(contests_state.contests_db_path())
    db.create_table()
    row = db.get_live_contest("GOLF", entry_fee=25)
    db.close()
    assert row is not None
    assert row[0] == 101


def test_contests_state_requires_env(monkeypatch):
    monkeypatch.delenv("DFS_STATE_DIR", raising=False)
    with pytest.raises(RuntimeError, match="DFS_STATE_DIR"):
        contests_state.contests_db_path()
```

**Step 2: Run the tests to see them fail**

Run: `uv run pytest tests/test_contests_state.py -v`
Expected: FAIL with `ModuleNotFoundError` for `contests_state`

**Step 3: Implement `contests_state` helper**

```python
# dk_results/contests_state.py
from __future__ import annotations

from pathlib import Path

from dfs_common import contests, state
from classes.contest import Contest


def contests_db_path() -> Path:
    return state.contests_db_path()


def ensure_schema() -> Path:
    return contests.init_schema(contests_db_path())


def upsert_contests(items: list[Contest]) -> None:
    ensure_schema()
    rows = []
    for c in items:
        rows.append(
            {
                "dk_id": c.id,
                "sport": c.sport,
                "name": c.name,
                "start_date": c.start_dt.isoformat(sep=" "),
                "draft_group": c.draft_group,
                "total_prizes": c.total_prizes,
                "entries": c.entries,
                "positions_paid": None,
                "entry_fee": c.entry_fee,
                "entry_count": c.entry_count,
                "max_entry_count": c.max_entry_count,
                "completed": 0,
                "status": None,
            }
        )
    contests.upsert_contests(contests_db_path(), rows)


def update_contest_status(
    *,
    dk_id: int,
    positions_paid: int | None,
    status: str | None,
    completed: int,
    entries: int | None = None,
) -> None:
    ensure_schema()
    base = {
        "dk_id": dk_id,
        "positions_paid": positions_paid,
        "status": status,
        "completed": completed,
    }
    if entries is not None:
        base["entries"] = entries
    contests.upsert_contests(contests_db_path(), [base])
```

**Step 4: Update dk_results to use shared DB + dfs_common writes**

- Replace hardcoded `contests.db` paths with `contests_state.contests_db_path()`.
- In `find_new_double_ups.py:process_sport`, call `contests_state.upsert_contests(matching_contests)` instead of `db.insert_contests(matching_contests)`.
- In `update_contests.py:db_update_contest`, call `contests_state.update_contest_status(...)` after successful update to keep shared state in sync (or replace update to use shared state only).
- Ensure `ContestDatabase` instances are constructed with `contests_state.contests_db_path()` so reads use the shared DB.

**Step 5: Re-run dk_results tests**

Run: `uv run pytest tests/test_contests_state.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add contests_state.py find_new_double_ups.py update_contests.py db_main.py bot/discord_bot.py classes/dklineup.py tests/test_contests_state.py
git commit -m "feat: share contest state via dfs_common"
```

---

### Task 4: Add optional read path in `read_datagolf`

**Worktree:** create in `read_datagolf/.worktrees/contest-state` using `using-git-worktrees`

**Files:**
- Create: `read_datagolf/contest_state.py`
- Modify: `read_datagolf/read_datagolf.py`
- Create: `read_datagolf/tests/test_contest_state.py`

**Step 1: Write failing tests**

```python
# read_datagolf/tests/test_contest_state.py
import pytest

from dfs_common import contests
import contest_state


def _row(dk_id: int):
    return {
        "dk_id": dk_id,
        "sport": "GOLF",
        "name": "Contest",
        "start_date": "2024-01-01 00:00:00",
        "draft_group": 1,
        "total_prizes": 1000,
        "entries": 200,
        "positions_paid": 100,
        "entry_fee": 25,
        "entry_count": 0,
        "max_entry_count": 1,
        "completed": 0,
        "status": "LIVE",
    }


def test_contest_state_returns_none_without_env(monkeypatch):
    monkeypatch.delenv("DFS_STATE_DIR", raising=False)
    assert contest_state.get_live_golf_contest() is None


def test_contest_state_reads_live_contest(tmp_path, monkeypatch):
    monkeypatch.setenv("DFS_STATE_DIR", str(tmp_path))
    db_path = tmp_path / "contests.sqlite"
    contests.init_schema(db_path)
    contests.upsert_contests(db_path, [_row(99)])
    row = contest_state.get_live_golf_contest()
    assert row is not None
    assert row.dk_id == 99
```

**Step 2: Run the tests to see them fail**

Run: `uv run pytest tests/test_contest_state.py -v`
Expected: FAIL with `ModuleNotFoundError` for `contest_state`

**Step 3: Implement helper + optional main integration**

```python
# read_datagolf/contest_state.py
from __future__ import annotations

import os
from dfs_common import contests


def get_live_golf_contest():
    if not os.getenv("DFS_STATE_DIR"):
        return None
    try:
        return contests.get_live_contest(None, sport="GOLF")
    except RuntimeError:
        return None
```

```python
# read_datagolf/read_datagolf.py
from contest_state import get_live_golf_contest

# ... inside main(), after sheet = DFSSheet(sport)
if getenv("DG_USE_CONTEST_STATE", "").lower() in {"1", "true", "yes"}:
    live = get_live_golf_contest()
    if live:
        sheet.add_contest_details(live.name, live.positions_paid)
```

**Step 4: Re-run read_datagolf tests**

Run: `uv run pytest tests/test_contest_state.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add contest_state.py read_datagolf.py tests/test_contest_state.py
git commit -m "feat: optional read of live contest state"
```

---

### Task 5: Verification sweep

**Step 1: Run dfs_common tests**

Run: `uv run pytest`
Expected: PASS

**Step 2: Run dk_results tests**

Run: `uv run pytest`
Expected: PASS

**Step 3: Run read_datagolf tests**

Run: `uv run pytest`
Expected: PASS

---

## Execution Handoff

Plan complete and saved to `docs/plans/2026-02-07-contest-state-sharing.md`. Two execution options:

1. Subagent-Driven (this session)
2. Parallel Session (separate)

Which approach?
