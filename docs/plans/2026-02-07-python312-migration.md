# Python 3.12 Migration Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Move dfs_common, then read_datagolf, nba_sheet, and dk_results to Python 3.12+ by updating metadata, regenerating locks, and verifying tests.

**Architecture:** Update requires-python metadata and any Python-version pins while keeping code behavior unchanged. Regenerate uv.lock to capture compatible dependency resolutions. Validate with existing test suites.

**Tech Stack:** Python, uv, pytest, ruff

---

### Task 1: dfs_common metadata bump

**Files:**
- Modify: `pyproject.toml`
- Test: `tests/test_sheets.py`, `tests/test_sheets_helpers.py`, `tests/test_discord.py`

**Step 1: Update requires-python**
Set `requires-python = ">=3.12"` in `pyproject.toml`.

**Step 2: Sync dependencies**
Run: `uv sync`
Expected: lockfile updated without errors.

**Step 3: Run tests**
Run: `uv run pytest`
Expected: PASS.

**Step 4: Commit**
Run:
```bash
git add pyproject.toml uv.lock
git commit -m "Raise minimum Python to 3.12"
```

---

### Task 2: read_datagolf metadata bump

**Files:**
- Modify: `pyproject.toml`
- Test: `tests/test_dfssheet.py` (and full suite)

**Step 1: Update requires-python**
Set `requires-python = ">=3.12"` in `pyproject.toml`.

**Step 2: Sync dependencies**
Run: `uv sync`
Expected: lockfile updated without errors.

**Step 3: Run tests**
Run: `uv run pytest`
Expected: PASS (52 tests).

**Step 4: Commit**
Run:
```bash
git add pyproject.toml uv.lock
git commit -m "Raise minimum Python to 3.12"
```

---

### Task 3: nba_sheet metadata bump

**Files:**
- Modify: `pyproject.toml`
- Test: `tests/test_google_sheets_service.py` (and full suite)

**Step 1: Update requires-python**
Set `requires-python = ">=3.12"` in `pyproject.toml`.

**Step 2: Sync dependencies**
Run: `uv sync`
Expected: lockfile updated without errors.

**Step 3: Run tests**
Run: `uv run pytest`
Expected: PASS (114 tests).

**Step 4: Commit**
Run:
```bash
git add pyproject.toml uv.lock
git commit -m "Raise minimum Python to 3.12"
```

---

### Task 4: dk_results metadata bump

**Files:**
- Modify: `pyproject.toml`
- Test: `tests/classes/test_dfssheet.py` (and full suite)

**Step 1: Update requires-python**
Set `requires-python = ">=3.12"` in `pyproject.toml`.

**Step 2: Sync dependencies**
Run: `uv sync`
Expected: lockfile updated without errors.

**Step 3: Run tests**
Run: `uv run pytest`
Expected: PASS (247 tests).

**Step 4: Commit**
Run:
```bash
git add pyproject.toml uv.lock
git commit -m "Raise minimum Python to 3.12"
```
