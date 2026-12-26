# Workflow

## Branches

Do not use merge commits. Rebase feature branches onto their integration
branch, then merge with `git merge --ff-only`.

## Commit messages

Use the format `type(scope): lowercase summary`, with no trailing period and an
imperative, concise summary. The scope is optional. The types are `feat`, `fix`,
`perf`, `refactor`, `test`, `docs`, `build`, `ci` and `chore`. The summary starts
with a lowercase letter, digit or one of `` ` . / _ - ``.
Non-conforming commit messages are not allowed.

PR titles follow the same rule, because a squash merge uses the title as the
commit subject. `py-standard-commit-subject` enforces it in the
[commit hook](TESTING.md#commit-hook) and in the `pr-title` CI check.

## Handoff

In the final response, include:

1. What changed (files and behavior).
2. What commands were run.
3. What passed or failed.
4. Any follow-up risk or next step, if applicable.
