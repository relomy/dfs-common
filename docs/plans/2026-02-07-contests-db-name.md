# Contests DB Renaming Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make the shared state default file `contests.db` and keep docs/tests in sync across `dfs_common`, `read_datagolf`, and `dk_results`.

**Architecture:** Update the central `dfs_common.state` helper, rewrite any helpers/tests that reference the old `contests.sqlite` filename, and reflect the new default in README tables.

**Tech Stack:** Python 3.12, uv, pytest

---

### Task 1: dfs_common state update and tests

**Files:**
- Modify: `src/dfs_common/state.py`
- Modify: `tests/test_state.py`, `tests/test_contests.py`
- Test: `uv run pytest` (dfs_common)

**Step 1-2:** No new tests required (constant rename).

**Step 3:** Change the doc string to mention `contests.db`, return `require_state_dir() / "contests.db"`, and update tests to assert against `.db`.

**Step 4:** Run `uv run pytest`.

**Step 5:** Commit with message `Use contests.db as default state file`.

---

### Task 2: read_datagolf updates

**Files:**
- Modify: `contest_state.py`
- Modify: `tests/test_contest_state.py`
- Modify: `README.md` references to the shared state file
- Test: `uv run pytest tests/test_contest_state.py` (and full suite after)

**Step 3:** Build the path using `"contests.db"`, adjust the tests and README descriptions accordingly.

**Step 4:** Run the focused test suite, followed by the full `uv run pytest` if needed.

**Step 5:** Commit with message `Point read_datagolf to contests.db`

---

### Task 3: dk_results references

**Files:**
- Modify: `README.md` table and prose that mention `contests.sqlite`
- Modify: `tests/test_contests_state.py` expectations
- Test: `uv run pytest tests/test_contests_state.py`

**Step 3:** Replace `contests.sqlite` with `contests.db` in docs/tests.

**Step 4:** Run the focused test suite.

**Step 5:** Commit with message `Document contests.db in dk_results`

---

### Task 4: Verification & docs note

**Steps:**
1. Run `uv run pytest` in each repo if not done already.
2. Update any README sections describing how to set `DFS_STATE_DIR` to mention `contests.db` explicitly.
3. Summarize next steps after everything passes.
