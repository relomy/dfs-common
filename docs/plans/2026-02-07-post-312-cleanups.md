# Post-3.12 Cleanup Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Modernize typing and small stdlib usage across dfs_common, read_datagolf, and dk_results now that the minimum Python is 3.12.

**Architecture:** Pure refactors and minor behavior improvements (timezone stdlib swap) without changing feature behavior. Keep commits small per repo.

**Tech Stack:** Python 3.12, uv, pytest

---

### Task 1: dfs_common typing modernizations

**Files:**
- Modify: `src/dfs_common/sheets.py:1-125`
- Modify: `src/dfs_common/discord.py:1-101`
- Test: `tests/test_sheets.py`, `tests/test_sheets_helpers.py`, `tests/test_discord.py`

**Step 1: Write the failing test**
No new tests required (typing-only). Skip.

**Step 2: Run test to verify it fails**
Skip.

**Step 3: Write minimal implementation**
- Replace `typing.Optional` / `typing.List` with `| None` and built-in generics.
- Move `Iterable` / `Callable` imports to `collections.abc`.

**Step 4: Run tests to verify they pass**
Run: `uv run pytest`
Expected: PASS.

**Step 5: Commit**
```bash
git add src/dfs_common/sheets.py src/dfs_common/discord.py
git commit -m "Modernize typing in dfs_common"
```

---

### Task 2: read_datagolf typing modernizations

**Files:**
- Modify: `datagolf_api.py:1-220`
- Modify: `dfssheet.py:1-120`
- Test: `tests/test_datagolf_api.py`, `tests/test_dfssheet.py`

**Step 1: Write the failing test**
No new tests required (typing-only). Skip.

**Step 2: Run test to verify it fails**
Skip.

**Step 3: Write minimal implementation**
- Replace `typing.Dict` / `typing.List` / `typing.Optional` with built-in generics and `| None`.
- Use `requests.Session | None` and `Exception | None` where applicable.
- Prefer `list[...]` return annotations.

**Step 4: Run tests to verify they pass**
Run: `uv run pytest`
Expected: PASS (52 tests).

**Step 5: Commit**
```bash
git add datagolf_api.py dfssheet.py
git commit -m "Modernize typing in read_datagolf"
```

---

### Task 3: dk_results timezone stdlib swap

**Files:**
- Modify: `db_main.py:1-40, 328`
- Modify: `pyproject.toml:9`
- Test: `tests/test_update_contests.py` (full suite)

**Step 1: Write the failing test**
No new tests required (stdlib swap). Skip.

**Step 2: Run test to verify it fails**
Skip.

**Step 3: Write minimal implementation**
- Replace `from pytz import timezone` with `from zoneinfo import ZoneInfo`.
- Replace `datetime.datetime.now(timezone("US/Eastern"))` with `datetime.datetime.now(ZoneInfo("America/New_York"))`.
- Remove `pytz` from dependencies in `pyproject.toml`.

**Step 4: Run tests to verify they pass**
Run: `uv run pytest`
Expected: PASS (247 tests).

**Step 5: Commit**
```bash
git add db_main.py pyproject.toml uv.lock
git commit -m "Use zoneinfo instead of pytz"
```

---

### Task 4: dk_results cookieservice typing + pathlib

**Files:**
- Modify: `classes/cookieservice.py:1-90`
- Test: `tests/classes/test_cookieservice.py`

**Step 1: Write the failing test**
No new tests required (refactor only). Skip.

**Step 2: Run test to verify it fails**
Skip.

**Step 3: Write minimal implementation**
- Replace `os.path.exists` with `Path.exists()` using `pathlib.Path`.
- Replace `typing.Optional` with `| None` and `Iterable` from `collections.abc`.

**Step 4: Run tests to verify they pass**
Run: `uv run pytest tests/classes/test_cookieservice.py -v`
Expected: PASS.

**Step 5: Commit**
```bash
git add classes/cookieservice.py
git commit -m "Modernize cookieservice typing and pathlib usage"
```

---

### Task 5: dk_results misc typing cleanup

**Files:**
- Modify: `classes/dfssheet.py:1-10`
- Modify: `bot/discord_bot.py:1-230`
- Modify: `classes/sport.py:1-40`
- Test: `tests/classes/test_dfssheet.py`, `tests/bot/test_discord_bot.py`, `tests/classes/test_sport.py`

**Step 1: Write the failing test**
No new tests required (typing-only). Skip.

**Step 2: Run test to verify it fails**
Skip.

**Step 3: Write minimal implementation**
- Replace `Optional` / `Type` / `TypeAlias` usage with 3.12-native typing where possible.
- Use built-in generics (`list`, `dict`) and `| None`.

**Step 4: Run tests to verify they pass**
Run: `uv run pytest`
Expected: PASS.

**Step 5: Commit**
```bash
git add classes/dfssheet.py bot/discord_bot.py classes/sport.py
git commit -m "Modernize typing in dk_results"
```
