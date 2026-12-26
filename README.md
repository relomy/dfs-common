# dfs_common

Shared Sheets and Discord primitives for DFS tooling.

## Tooling
See [`docs/TESTING.md`](docs/TESTING.md) for setup, checks, and completion gates.

## What's Inside
- Sheets client utilities and helpers (`dfs_common.sheets`)
- Discord webhook sender (`dfs_common.discord`)

## Install
In a project that uses [uv](https://docs.astral.sh/uv/), add this to `pyproject.toml`, choosing
the release tag to pin, then run `uv sync`:

```toml
[project]
dependencies = [
  "dfs-common",
]

[tool.uv.sources]
dfs-common = { git = "https://github.com/relomy/dfs-common", tag = "v0.4.0" }
```

## Sheets Helpers
See `docs/sheets-helpers.md` for `SheetClient`, its sheet lookups, retries, errors
and how to fake the Sheets backend in tests.

## Environment
Copy `env.example` and set `DFS_STATE_DIR` to the directory where `contests.db`
lives. dk_results writes that database; `dfs_common.contests` only reads it.

Google Sheets access needs a Google service account key file. The calling project supplies it
and passes its path to `dfs_common.sheets.service_account_provider`; `dfs-common` ships no key
and needs none of its own. Without an argument, the path is `client_secret.json` in the running
process's working directory. The returned provider raises a `FileNotFoundError` (with the
missing path) when called, if there is no file at that path.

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
