# Changelog

## Unreleased

### Changed (behaviour change for callers)
- `WebhookSender.send_message` now raises `dfs_common.discord.WebhookSendError`
  when a message is not delivered: on a network error, or on a non-2xx
  response after the existing 429 retry. Previously the failure was only
  logged and the call returned `None`, so callers could not tell a lost
  message from a delivered one. Callers that relied on fire-and-forget sends
  must now catch `WebhookSendError`. An empty message is still a logged no-op.
