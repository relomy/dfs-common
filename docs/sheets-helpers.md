# Sheets Helpers

`SheetClient` sends its Sheets v4 REST requests through an authorized HTTP
session (google-auth's `AuthorizedSession` in production). There is no
googleapiclient service object and no discovery document.

## Creating a client

```python
from dfs_common.sheets import SheetClient, normalize_range, service_account_provider

client = SheetClient(
    spreadsheet_id="spreadsheet-id",
    credentials_provider=service_account_provider("client_secret.json"),
)

first_sheet = client.get_first_sheet_name()
full_range = normalize_range("A1:B2", first_sheet)
gids = client.get_sheet_gids()
```

`service_account_provider(secret_file, scopes)` returns a callable that loads the
service-account file and returns an `AuthorizedSession`. The client calls it once,
on its first request, and reuses the session.

To inject a session directly, pass `session=`. Any object with a `requests`-style
`request(method, url, params=None, json=None, timeout=None)` method works; it must
return an object with `status_code`, `content` and `json()`.

## Sheet lookups

### `SheetClient.get_sheet_gids()`
Returns a mapping of worksheet title to gid (sheetId) for the spreadsheet.
Only entries with `title: str` and `sheetId: int` are included.

### `SheetClient.get_first_sheet_name()`
Returns the title of the first worksheet in the spreadsheet.

### `SheetClient.find_sheet_id(title, partial=False)`
Returns the sheetId for an exact (or, with `partial=True`, substring) title match,
or `None`.

All three read the client's stored sheet properties (see "Request reuse" below),
so together they send at most one metadata request.

### `normalize_range(cell_range, sheet_name)`
If `cell_range` already includes a `!`, it is returned unchanged. Otherwise the
function prefixes the provided sheet name.

## Errors

A non-2xx response raises `dfs_common.sheets.SheetsApiError` with `status` (the
HTTP status), `reason` (Google's error reason, else its error status such as
`INVALID_ARGUMENT`; empty if the body has neither), `message` (Google's error
message, or the raw body if it is not JSON), plus the request's `method` and `url`. A connection or timeout error left
after the last retry propagates as the underlying `requests` exception. Every
request has a 60-second timeout.

## `SheetClient(..., num_retries=0)`

Set `num_retries` to retry transient failures (429, 5xx, rate-limit 403 whose
reason is `rateLimitExceeded` or `userRateLimitExceeded`, and connection or
timeout errors, including a connection dropped mid-response) on every
`SheetClient` call. Other 4xx responses, including any other 403, are not
retried. Before retry `n` the client waits `random() * 2**n` seconds (up to 2,
4, 8, ... seconds), as googleapiclient's `execute(num_retries=N)` did, and
logs a warning on its logger. `num_retries=5` waits at most 62 seconds in total.
The default `0` sends one attempt. Pass `sleep=` to replace `time.sleep` (tests
use this to skip the waits).

Every request `SheetClient` sends is idempotent (absolute updates, clears and
reads), so a retry after a write Google already applied is harmless.

## Request reuse

A `SheetClient` creates its session once and reuses it for every request. It
fetches the spreadsheet's sheet properties (title, sheet ID and grid size, via
the `fields` mask) the first time a write or a sheet lookup needs them, and keeps
that copy for the client's lifetime. A client used only for `get_values` or
`clear_range` sends no metadata request.

- When the client widens a sheet, it updates its own copy, so a later write
  needing the same width sends no second resize.
- If `find_sheet_id` (or a write) doesn't find a sheet title in the copy, the
  client fetches once more before giving up, so sheets created after the first
  fetch are still found. `get_sheet_gids` and `get_first_sheet_name` do not
  refetch.
- Changes made outside the client (another process resizing a sheet) are not
  seen. Create a client per run, as the consumers do, to bound staleness.

## Faking the Sheets backend in tests

Inject a fake session that records each request and returns canned JSON:

```python
import json


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.status_code = status_code
        self.content = json.dumps(payload).encode()

    def json(self):
        return json.loads(self.content)


class FakeSession:
    def __init__(self):
        self.calls = []

    def request(self, method, url, params=None, json=None, timeout=None):
        self.calls.append((method, url, params, json))
        if method == "GET" and "/values/" not in url:  # spreadsheet metadata
            return FakeResponse({"sheets": [{"properties": {"title": "NBA", "sheetId": 7}}]})
        return FakeResponse({})


client = SheetClient("spreadsheet-id", session=FakeSession())
```

The requests the client sends (`BASE` is
`https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}`; ranges are
percent-encoded, e.g. `NBA!A1` → `NBA%21A1`):

| Call | Method and URL | Query | JSON body |
| --- | --- | --- | --- |
| sheet properties | `GET BASE` | `fields=sheets.properties(sheetId,title,gridProperties(rowCount,columnCount))` | — |
| resize, formatted write | `POST BASE:batchUpdate` | — | `{"requests": [...]}` |
| `write_values` | `PUT BASE/values/{range}` | `valueInputOption=...` | `{"values": [...]}` |
| `get_values` | `GET BASE/values/{range}` | — | — |
| `clear_range` | `POST BASE/values/{range}:clear` | — | `{}` |

## `SheetClient.write_values_with_format(values, cell_range, formats, value_input_option="USER_ENTERED")`

Writes `values` to `cell_range` and applies a `NumberFormat` to selected cells within
that range, in a single `batchUpdate` call (`updateCells`), instead of a separate
values update plus a separate formatting call.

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
the values update endpoint.
