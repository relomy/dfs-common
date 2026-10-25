# Workflow

## Branches

Do not use merge commits. Rebase feature branches onto their integration
branch, then merge with `git merge --ff-only`.

## Commit messages

Use the format `type(scope): short summary`. Use a lowercase type (`feat`,
`fix`, `test`, `docs`, `chore`, etc.) and an imperative, concise summary.
Non-conforming commit messages are not allowed.

## Handoff

In the final response, include:

1. What changed (files and behavior).
2. What commands were run.
3. What passed or failed.
4. Any follow-up risk or next step, if applicable.
