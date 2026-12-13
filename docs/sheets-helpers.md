# Sheets Helpers

Small, auth-agnostic helpers for common Google Sheets tasks. These utilities accept
an already-configured Sheets API service and avoid owning credentials or I/O.

## Functions

### `get_sheet_gids(service, spreadsheet_id)`
Returns a mapping of worksheet title to gid (sheetId) for the spreadsheet.
Only entries with `title: str` and `sheetId: int` are included.

### `get_first_sheet_name(service, spreadsheet_id)`
Returns the title of the first worksheet in the spreadsheet.

### `normalize_range(cell_range, sheet_name)`
If `cell_range` already includes a `!`, it is returned unchanged. Otherwise the
function prefixes the provided sheet name.

## Examples

```python
from dfs_common.sheets import (
    SheetClient,
    get_first_sheet_name,
    get_sheet_gids,
    normalize_range,
    service_account_provider,
)

client = SheetClient(
    spreadsheet_id="spreadsheet-id",
    credentials_provider=service_account_provider("client_secret.json"),
)

service = client.service
first_sheet = get_first_sheet_name(service, "spreadsheet-id")

full_range = normalize_range("A1:B2", first_sheet)

gids = get_sheet_gids(service, "spreadsheet-id")
```

## Notes
- These helpers are intentionally minimal and do not handle auth or retries.
- Pass in the same service you already use for `SheetClient` or direct API calls.
- Both helpers request only sheet properties (title, sheet ID and grid size).

## `SheetClient(..., num_retries=0)`

Set `num_retries` to retry transient errors (5xx, 429, rate-limit 403, and
connection or timeout errors) on every `SheetClient` call. Each request is sent
through googleapiclient's `execute(num_retries=N)`, which waits
`random() * 2**n` seconds before retry `n` (up to 2, 4, 8, ... seconds).
`num_retries=5` waits at most 62 seconds in total. The default `0` sends one
attempt and calls `execute()` with no arguments. The module-level helpers above
do not retry.

Every request `SheetClient` sends is idempotent (absolute updates, clears and
reads), so a retry after a write Google already applied is harmless.

## `SheetClient` request reuse

A `SheetClient` builds its spreadsheets API resource once and reuses it for
every request. It fetches the spreadsheet's sheet properties (title, sheet ID
and grid size) the first time a write or `find_sheet_id` needs them, and keeps
that copy for the client's lifetime. A client used only for `get_values` or
`clear_range` sends no metadata request.

- When the client widens a sheet, it updates its own copy, so a later write
  needing the same width sends no second resize.
- If a sheet title isn't in the copy, the client fetches once more before
  giving up, so sheets created after the first fetch are still found.
- Changes made outside the client (another process resizing a sheet) are not
  seen. Create a client per run, as the consumers do, to bound staleness.

## `SheetClient.write_values_with_format(values, cell_range, formats, value_input_option="USER_ENTERED")`

Writes `values` to `cell_range` and applies a `NumberFormat` to selected cells within
that range, in a single `batchUpdate` call (`updateCells`), instead of a separate
`values().update()` plus a separate formatting call.

`NumberFormat` is a small set of pinned, generic display-shape patterns —
`NumberFormat.CURRENCY`, `NumberFormat.PERCENT`, and `NumberFormat.DECIMAL(n)` — not DFS
concepts like "salary" or "points". A consuming repo maps its own columns onto these.

```python
from dfs_common.sheets import NumberFormat

client.write_values_with_format(
    [["Alice", 50000]],
    "Lineup!A2:B2",
    [("B2", NumberFormat.CURRENCY)],
)
```

`formats` is a list of `(range, NumberFormat)` pairs; each range must fall within
`cell_range` on the same sheet. `write_values()` itself is unchanged and keeps using
`values().update()`.
