# dfs_common

Shared Sheets and Discord primitives for DFS tooling.

## What's Inside
- Sheets client utilities and helpers (`dfs_common.sheets`)
- Discord webhook sender (`dfs_common.discord`)

## Sheets Helpers
See `docs/sheets-helpers.md` for the helper functions added in v0.1.1.

## Environment
Copy `env.example` and set `DFS_STATE_DIR` to the directory where `contests.db`
lives. The helper writes the shared contests database to `$DFS_STATE_DIR/contests.db`.
