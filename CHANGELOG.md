# Changelog

## Unreleased

- Adopts py-standard v0.4.0.

### Changed (breaking for callers)
- `dfs_common.contests` only reads the shared `contests` table, which
  dk_results defines and writes. `init_schema`, `upsert_contests`,
  `update_contest_status` and `get_live_contests` are removed;
  `get_live_contest` and `ContestRow` are unchanged.

## 0.4.0 - 2026-12-12

### Changed
- `SheetClient` sends its Sheets v4 requests as plain authorized HTTPS calls
  through google-auth instead of googleapiclient, removing the ~170 MB
  discovery-resource build and the ~30 MB import from every Sheets-writing run
  (#40). Column expansion, the once-per-client masked sheet properties, the
  `find_sheet_id` refetch on a miss and `num_retries` behave as in 0.3.0;
  `write_values`, `write_values_with_format`, `clear_range`, `get_values` and
  `find_sheet_id` keep their signatures and results. Every request now has a
  60-second timeout, as googleapiclient's HTTP client had. The retry warning
  that googleapiclient logged on `googleapiclient.http` is now logged at the
  same level on the client's own logger (`dfs_common.sheets` by default).
- New `SheetClient(..., sleep=time.sleep)` parameter: the function called to
  wait between retries; tests pass a fake to skip the waits.
- A client given neither a session nor a credentials provider now raises
  `RuntimeError("No Sheets session or credentials provider configured")` on
  its first request; the message said "service" before.

### Changed (breaking for callers)
- `SheetClient(service=...)` is now `SheetClient(session=...)`. A session is
  any object with a `requests`-style `request(method, url, params=, json=,
  timeout=)` method, e.g. google-auth's `AuthorizedSession`. Test fakes shaped
  like googleapiclient (`spreadsheets().values().update(...).execute()`) no
  longer work; see "Faking the Sheets backend in tests" in
  `docs/sheets-helpers.md`.
- The `SheetClient.service` property is removed; there is no raw service object.
- The module-level helpers `get_sheet_gids(service, spreadsheet_id)` and
  `get_first_sheet_name(service, spreadsheet_id)` are removed. Use
  `SheetClient.get_sheet_gids()` and `SheetClient.get_first_sheet_name()`,
  which read the client's stored sheet properties (no extra request when the
  client already has them) and, unlike the helpers, retry with `num_retries`.
- `service_account_provider(...)` keeps its arguments but its provider now
  returns a google-auth `AuthorizedSession` instead of a built googleapiclient
  service.
- A non-2xx Sheets response raises the new
  `dfs_common.sheets.SheetsApiError` (with `status`, `reason`, `message`,
  `method` and `url`) instead of googleapiclient's `HttpError`. A connection
  or timeout error left after the last retry raises the underlying
  `requests` exception.
- google-api-python-client is no longer a dependency, nor are its
  transitive-only packages (google-api-core, google-auth-httplib2,
  googleapis-common-protos, httplib2, proto-plus, protobuf, pyparsing,
  uritemplate); the `httplib2>=0.32.0` pin is dropped. Callers that import
  googleapiclient themselves must depend on it directly.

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
