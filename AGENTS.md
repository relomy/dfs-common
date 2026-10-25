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
- Complexity limits and ratchet checks are listed in `docs/TESTING.md`.

## Working Style
- Make the smallest safe change that solves the request.
- Prefer editing existing code over adding new abstractions.
- Avoid unrelated refactors.

## Preferred Commands (Enforced-Lite)
Use the commands in `docs/TESTING.md` as defaults, unless blocked by an environment issue.

## Change Boundaries
- Keep edits in this repository unless the user explicitly asks for cross-repo changes.
- Coordinate downstream updates only when changing the public API, dependency contract, or supported Python range.

## Task-triggered guidance
- For verification or completion work, follow [`docs/TESTING.md`](docs/TESTING.md), which owns setup, checks, enforcement, and completion gates.
- For branch/base/rebase/merge, commit, PR/review, or handoff work, start with [`docs/WORKFLOW.md`](docs/WORKFLOW.md) for applicable existing guidance.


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
