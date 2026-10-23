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

## Releases and Downstream Compatibility

`dfs-common` uses SemVer-style release tags in the form `vX.Y.Z`.

For each release:

1. Update `project.version` in `pyproject.toml`.
2. Update and commit `uv.lock`.
3. Move the Unreleased entries in `CHANGELOG.md` under the new version heading, and leave an empty `## Unreleased` heading above it.
4. Run the required formatting, linting, type-checking, complexity, and test commands.
5. Push the release commit and create an annotated, immutable tag.
6. Do not move or reuse an existing release tag.

Sister repositories consume `dfs-common` through release tags and commit their own
resulting `uv.lock` files. Routine releases do not require updates to sister repositories.

Coordinate downstream updates only when changing the public API, dependency contract, or
supported Python range. The supported Python range is declared in `pyproject.toml` and
enforced by CI.
