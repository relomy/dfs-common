# Testing

Run commands from the repository root. Use `uv sync --all-groups` to set up
the environment, also in a fresh checkout.

## Commit hook

Enable it once per clone:

```sh
git config core.hooksPath .githooks
```

`.githooks/commit-msg` rejects a commit subject that does not match the rule in
[`WORKFLOW.md`](WORKFLOW.md#commit-messages). With `core.hooksPath` set, Git no
longer runs hooks in `.git/hooks`. The setting is shared by every worktree of the
clone, and a worktree without `.githooks/` runs no hook.

## Checks

- Mandatory pre-merge formatter: `uv run --group quality ruff format .`.
- Format check: `uv run --group quality ruff format --check .`.
- Lint: `uv run --group quality ruff check .`.
- Types: `uv run --group quality ty check`.
- Complexity floor: `uv run --group quality xenon --max-absolute B src`.
- Complexity ratchet: `uv run --group quality complexity-ratchet --base origin/main --worktree`.
- Tests: `uv run pytest`.
- py-standard (CI): `uv run --locked --group dev py-standard-check`.
- py-standard (local, also compares `.venv` with `uv.lock`): the same command with `--local`.

## Completion gates

Before claiming completion:

1. Run relevant tests for touched functionality.
2. Run the mandatory pre-merge formatter with the same priority as tests.
3. Run quality and type checks relevant to touched files.
4. Report any failing checks with exact commands and failure summaries.

Docs-only changes may skip tests.
