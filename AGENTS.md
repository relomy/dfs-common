# AGENTS.md

## Scope
These instructions are self-contained for this repository.
Apply them for all work under `dfs_common/`.

## Repository Context
- Stack: Python
- Python: `>=3.11,<3.12`
- Package manager / runner: `uv`
- Source code: `src/`
- Tests: `tests/`
- Complexity floor: `uv run --group quality xenon --max-absolute C src`.
- Complexity ratchet: `uv run --group quality complexity-ratchet --base origin/main --worktree`.

## Working Style
- Make the smallest safe change that solves the request.
- Prefer editing existing code over adding new abstractions.
- Avoid unrelated refactors.
- Ask before changing behavior that can affect downstream repos.

## Preferred Commands (Enforced-Lite)
Use the commands in README.md's "Tooling" section as defaults, unless blocked by an environment issue.

## Change Boundaries
- Keep edits in this repository unless the user explicitly asks for cross-repo changes.
- If another repo needs coordinated updates, stop and ask first.

## Verification Before Completion
Before claiming completion:
1. Run relevant tests for touched functionality.
2. Mandatory pre-merge gate: run `uv run --group quality ruff format .` with the same priority as tests.
3. Run quality and type checks relevant to touched files.
4. Report any failing checks with exact commands and failure summaries.

## Commit Message Style
- Required format: `type(scope): short summary`
- Use lowercase `type` (`feat`, `fix`, `test`, `docs`, `chore`, etc.)
- Keep summary imperative and concise.
- Non-conforming commit messages are not allowed.

## Output Expectations
In the final response, include:
1. What changed (files and behavior).
2. What commands were run.
3. What passed or failed.
4. Any follow-up risk or next step, if applicable.
