# AGENTS.md

## Scope
These instructions are self-contained for this repository.
Apply them for all work under `dfs_common/`.

## Repository Context
- Stack: Python
- Python support: see `pyproject.toml`; CI must test the declared range
- Package manager / runner: `uv`
- Source code: `src/`
- Tests: `tests/`
- Complexity floor: `uv run --group quality xenon --max-absolute C src`.
- Complexity ratchet: `uv run --group quality complexity-ratchet --base origin/main --worktree`.

## Working Style
- Make the smallest safe change that solves the request.
- Prefer editing existing code over adding new abstractions.
- Avoid unrelated refactors.

## Preferred Commands (Enforced-Lite)
Use the commands in README.md's "Tooling" section as defaults, unless blocked by an environment issue.

## Change Boundaries
- Keep edits in this repository unless the user explicitly asks for cross-repo changes.
- Coordinate downstream updates only when changing the public API, dependency contract, or supported Python range.

## Verification Before Completion
Check commands are listed in `docs/TESTING.md`. Before claiming completion:
1. Run relevant tests for touched functionality.
2. Mandatory pre-merge gate: run `uv run --group quality ruff format .` with the same priority as tests.
3. Run quality and type checks relevant to touched files.
4. Report any failing checks with exact commands and failure summaries.

## Branches
- No merge commits: rebase feature branches onto their integration branch, then merge with `git merge --ff-only`.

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

## Agent skills

### Issue tracker

Issues live in GitHub Issues (`relomy/dfs-common`). See `docs/agents/issue-tracker.md`.

### Triage labels

Default label vocabulary — `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context — one root `GLOSSARY.md` + `docs/adr/`. See `docs/agents/domain.md`.

## Release Coordination

When creating a release or changing versioning, read the
“Releases and Downstream Compatibility” section of `README.md`.

Routine releases use immutable tags and do not require sister-repository changes.
