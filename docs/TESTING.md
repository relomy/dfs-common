# Testing

Run from the repo root. `ruff format` is a mandatory gate alongside tests.

- Setup: `uv sync --all-groups`
- Format check: `uv run --group quality ruff format --check .`
- Lint: `uv run --group quality ruff check .`
- Types: `uv run --group quality ty check`
- Complexity floor: `uv run --group quality xenon --max-absolute C src`
- Complexity ratchet: `uv run --group quality complexity-ratchet --base origin/main --worktree`
- Tests: `uv run pytest`
