# dfs_common

Shared Sheets and Discord primitives for DFS tooling.

## Tooling
- Setup: `uv sync`
- Format: `uv run --group quality ruff format .`
- Lint: `uv run --group quality ruff check .`
- Types: `uv run --group quality ty check`
- Complexity Floor: `uv run --group quality xenon --max-absolute C src`
- Complexity Ratchet: `uv run --group quality complexity-ratchet --base origin/main --worktree`
- Tests: `uv run pytest`

## What's Inside
- Sheets client utilities and helpers (`dfs_common.sheets`)
- Discord webhook sender (`dfs_common.discord`)

## Sheets Helpers
See `docs/sheets-helpers.md` for the helper functions added in v0.1.1.

## Environment
Copy `env.example` and set `DFS_STATE_DIR` to the directory where `contests.db`
lives. The helper writes the shared contests database to `$DFS_STATE_DIR/contests.db`.

Google Sheets primitives rely on the Google service account key file `client_secret.json`
living in the repo root. `dfs_common.sheets.service_account_provider` raises a
`FileNotFoundError` (with the missing path) if it cannot find that file, so place the
credential file at the repository root before running any Sheets-enabled tooling.
