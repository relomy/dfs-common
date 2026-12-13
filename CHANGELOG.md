# Changelog

## Unreleased

## 0.3.0 - 2026-12-12

- Adopts py-standard v0.3.0.

### Changed
- Each `SheetClient` now builds its spreadsheets and values resources once,
  fetches masked sheet properties once per client, and keeps them updated after
  resizes; `find_sheet_id` refetches once on a miss, and `get_sheet_gids` and
  `get_first_sheet_name` use the same field mask (#37, #38). There is no public
  interface change; the effect is fewer Sheets requests and a lower memory
  peak. A client does not see a sheet resized by another process during its
  lifetime.

### Changed (behaviour change for callers)
- `load_json_config` now raises `TypeError` instead of `RuntimeError` when the
  JSON file's top level is not an object. Callers that caught `RuntimeError`
  for this case must catch `TypeError`.
- The Discord 429 `Retry-After` parsing in `discord.py` now catches only
  `AttributeError`, `TypeError` and `ValueError` (and logs at debug) instead
  of swallowing every exception; other errors now propagate.

## 0.2.1 - 2026-12-12

### Added
- `SheetClient(..., num_retries=N)` retries transient Sheets API errors (5xx,
  429, rate-limit 403, connection and timeout errors) on every client call,
  using googleapiclient's `execute(num_retries=N)` randomized exponential
  backoff (#34, #35). The default `0`
  keeps today's behaviour: one attempt, and `execute()` is called with no
  arguments.

## 0.2.0 - 2026-10-23

- Includes the sqlite connection close fix (9888fb5) in contests helpers, not previously released.
- Since v0.1.3: SheetClient reuses spreadsheet metadata for formatted writes (v0.1.4, #16).

### Added
- `WebhookSender.send_components(components)` posts a Discord Components V2
  message (the components plus the `IS_COMPONENTS_V2` flag, no `content`) to the
  webhook URL with `?with_components=true&wait=true` appended (`wait=true` makes
  Discord report a message that failed to save). It never chunks, retries a
  429 once like `send_message`, and raises `WebhookSendError` on failure.

### Changed (behaviour change for callers)
- `WebhookSender.send_message` now raises `dfs_common.discord.WebhookSendError`
  when a message is not delivered: on a network error, or on a non-2xx
  response after the existing 429 retry. Previously the failure was only
  logged and the call returned `None`, so callers could not tell a lost
  message from a delivered one. Callers that relied on fire-and-forget sends
  must now catch `WebhookSendError`. An empty message is still a logged no-op.
