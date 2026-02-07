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
from dfs_common.sheets import SheetClient, get_first_sheet_name, get_sheet_gids, normalize_range, service_account_provider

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
