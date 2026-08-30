# Sheets Helpers Design (2026-02-07)

## Goal
Add a small, stable set of generic Google Sheets helpers to `dfs_common.sheets` and wire them into app repos with minimal behavior changes.

## Scope
Add three standalone helpers:
- `get_sheet_gids(service, spreadsheet_id) -> dict[str, int]`
- `get_first_sheet_name(service, spreadsheet_id) -> str`
- `normalize_range(cell_range, sheet_name) -> str`

No changes to auth or `SheetClient` lifecycle; helpers accept an existing `service` to keep auth pluggable.

## Rationale
- Keeps `SheetClient` focused on low-level API calls.
- Allows incremental adoption in each repo with small diffs.
- Avoids behavior changes while centralizing common utilities.

## Planned Repo Wiring
- `dk_results`: replace local `fetch_sheet_gids` logic with `get_sheet_gids`.
- `nba_sheet`: use `get_first_sheet_name` and `normalize_range`.
- `read_datagolf`: no changes required now (no current usage).

## Testing
- Add unit tests in `dfs_common` for each helper.
- Update repo tests where they depend on inline implementations to patch the helper or service boundary.

## Out of Scope
- Formatting helpers like "Last Updated" values (remain app-specific).
- Any change to existing auth or spreadsheet configuration.
- App-specific *naming* of number formats (e.g. `SALARY`, `POINTS`) stays out of scope here.
  A later, generic `SheetClient.write_values_with_format` + `NumberFormat` (`CURRENCY`,
  `PERCENT`, `DECIMAL(n)`) mechanism (issue #9) is in scope: it's a display-shape
  mechanism, not DFS vocabulary, so it doesn't reverse this note.
