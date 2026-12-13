# Testing

Run commands from the repository root. Use `uv sync --all-groups` to set up
the environment.

## Checks

- Mandatory pre-merge formatter: `uv run --group quality ruff format .`.
- Format check: `uv run --group quality ruff format --check .`.
- Lint: `uv run --group quality ruff check .`.
- Types: `uv run --group quality ty check`.
- Complexity floor: `uv run --group quality xenon --max-absolute B src`.
- Complexity ratchet: `uv run --group quality complexity-ratchet --base origin/main --worktree`.
- Tests: `uv run pytest`.
- py-standard (CI): `uvx --from git+https://github.com/relomy/py-standard@v0.3.0 py-standard-check`.
- py-standard (local, also compares `.venv` with `uv.lock`): the same command with `--local`.

## Completion gates

Before claiming completion:

1. Run relevant tests for touched functionality.
2. Run the mandatory pre-merge formatter with the same priority as tests.
3. Run quality and type checks relevant to touched files.
4. Report any failing checks with exact commands and failure summaries.

Docs-only changes may skip tests.
