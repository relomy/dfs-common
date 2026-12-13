import logging
import random
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Literal
from urllib.parse import quote

import requests
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

DEFAULT_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# Returns a `requests`-style session (`request(method, url, params=, json=, timeout=)`)
# that authorizes each request, e.g. google-auth's `AuthorizedSession`.
CredentialsProvider = Callable[[], Any]
_RANGE_RE = re.compile(r"^(?:(?P<sheet>[^!]+)!)?(?P<start>[A-Z]+)\d*(?::(?P<end>[A-Z]+)\d*)?$")
_CELL_REF_RE = re.compile(r"^(?P<col>[A-Z]+)(?P<row>\d+)$")
# Field mask for metadata requests: sheet titles, IDs and grid size only.
_SHEET_PROPERTIES_FIELDS = "sheets.properties(sheetId,title,gridProperties(rowCount,columnCount))"
_SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
# googleapiclient's default socket timeout, kept so a stalled request still fails.
_REQUEST_TIMEOUT_SECONDS = 60
# Connection failures, including one dropped mid-response, and timeouts.
_TRANSIENT_ERRORS = (
    requests.ConnectionError,
    requests.exceptions.ChunkedEncodingError,
    requests.Timeout,
)


class SheetsApiError(Exception):
    """A Sheets API request failed with a non-2xx response.

    `status` is the HTTP status code, `reason` Google's error reason (the first
    ``errors[].reason`` if present, else the error ``status`` such as
    ``INVALID_ARGUMENT``; empty if the body carried neither) and `message` Google's
    error message (or the raw body when it is not Google's JSON error shape).
    """

    def __init__(self, status: int, reason: str, message: str, *, method: str, url: str):
        self.status = status
        self.reason = reason
        self.message = message
        self.method = method
        self.url = url
        detail = f": {reason}" if reason else ""
        super().__init__(f"Sheets API {method} {url} returned {status}{detail}: {message}")

    @classmethod
    def from_response(cls, response: Any, *, method: str, url: str) -> "SheetsApiError":
        status = int(response.status_code)
        try:
            error = response.json()["error"]
        except (ValueError, KeyError, TypeError):
            error = None
        if not isinstance(error, dict):
            body = response.content.decode("utf-8", "replace") if response.content else ""
            return cls(status, "", body, method=method, url=url)
        errors = error.get("errors")
        first = errors[0] if isinstance(errors, list) and errors else None
        first_reason = first.get("reason") if isinstance(first, dict) else None
        reason = first_reason or error.get("status") or ""
        return cls(status, reason, error.get("message", ""), method=method, url=url)


_RATE_LIMIT_REASONS = frozenset({"rateLimitExceeded", "userRateLimitExceeded"})


def _is_retryable(error: SheetsApiError) -> bool:
    """429, 5xx and rate-limit 403s are transient, as in googleapiclient's `_should_retry_response`."""
    if error.status == 403:
        return error.reason in _RATE_LIMIT_REASONS
    return error.status == 429 or error.status >= 500


@dataclass(frozen=True)
class NumberFormat:
    """A Google Sheets number-format pattern, named by display shape.

    These are generic (any spreadsheet's currency/percent/decimal column can
    use them) rather than DFS-domain concepts; naming a format e.g. ``SALARY``
    is deliberately out of scope here and stays in each consuming repo.
    """

    pattern: str

    CURRENCY: ClassVar["NumberFormat"]
    PERCENT: ClassVar["NumberFormat"]

    @staticmethod
    def DECIMAL(places: int) -> "NumberFormat":
        if places < 0:
            raise ValueError("places must be >= 0")
        return NumberFormat("0" if places == 0 else "0." + "0" * places)


NumberFormat.CURRENCY = NumberFormat("$#,##0")
NumberFormat.PERCENT = NumberFormat("0.00%")


def normalize_range(cell_range: str, sheet_name: str | None) -> str:
    if "!" in cell_range or not sheet_name:
        return cell_range
    return f"{sheet_name}!{cell_range}"


def service_account_provider(
    secret_file: str = "client_secret.json",
    scopes: Iterable[str] = DEFAULT_SCOPES,
) -> CredentialsProvider:

    secret_path = Path(secret_file).expanduser()

    def _provider() -> Any:
        if not secret_path.is_file():
            raise FileNotFoundError(
                f"client secret not found at {secret_path}; please place "
                "a valid client_secret.json there"
            )

        credentials = service_account.Credentials.from_service_account_file(
            secret_path, scopes=list(scopes)
        )
        return AuthorizedSession(credentials)

    return _provider


def _value_to_cell_data(value: Any) -> dict[str, Any]:
    if value is None or value == "":
        return {"userEnteredValue": {"stringValue": ""}}
    if isinstance(value, (int, float)):
        return {"userEnteredValue": {"numberValue": value}}
    return {"userEnteredValue": {"stringValue": str(value)}}


def _format_region_fits(
    rows: list[list[dict[str, Any]]],
    row_offset: int,
    col_offset: int,
    format_rows: int,
    format_cols: int,
) -> bool:
    if row_offset < 0 or col_offset < 0 or row_offset + format_rows > len(rows):
        return False
    return all(col_offset + format_cols <= len(row) for row in rows)


def _resolve_format_grid(
    resolve_grid_range: Callable[[str], dict[str, Any]],
    rows: list[list[dict[str, Any]]],
    grid_range: dict[str, Any],
    sheet_name: str,
    cell_range: str,
    format_range: str,
) -> dict[str, Any]:
    """Resolve and validate `format_range` sits within `cell_range`'s grid; does not mutate `rows`."""
    target_range = format_range if "!" in format_range else f"{sheet_name}!{format_range}"
    format_grid = resolve_grid_range(target_range)
    if format_grid["sheetId"] != grid_range["sheetId"]:
        raise ValueError(
            f"format range {format_range!r} must be on the same sheet as {cell_range!r}"
        )

    row_offset = format_grid["startRowIndex"] - grid_range["startRowIndex"]
    col_offset = format_grid["startColumnIndex"] - grid_range["startColumnIndex"]
    format_rows = format_grid["endRowIndex"] - format_grid["startRowIndex"]
    format_cols = format_grid["endColumnIndex"] - format_grid["startColumnIndex"]
    if not _format_region_fits(rows, row_offset, col_offset, format_rows, format_cols):
        raise ValueError(f"format range {format_range!r} must be within {cell_range!r}")

    return format_grid


class SheetClient:
    def __init__(
        self,
        spreadsheet_id: str,
        *,
        session: Any | None = None,
        credentials_provider: CredentialsProvider | None = None,
        logger: logging.Logger | None = None,
        num_retries: int = 0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if num_retries < 0:
            raise ValueError("num_retries must be >= 0")
        self.spreadsheet_id = spreadsheet_id
        self.logger = logger or logging.getLogger(__name__)
        self.num_retries = num_retries
        self._session = session
        self._credentials_provider = credentials_provider
        self._sleep = sleep
        self._sheet_metadata: dict[str, Any] | None = None

    def _get_session(self) -> Any:
        """Create the HTTP session once, on first need, and reuse it for every request."""
        if self._session is None:
            if self._credentials_provider is None:
                raise RuntimeError("No Sheets session or credentials provider configured")
            self._session = self._credentials_provider()
        return self._session

    def _spreadsheet_url(self, suffix: str = "") -> str:
        return f"{_SHEETS_API}/{quote(self.spreadsheet_id, safe='')}{suffix}"

    def _values_url(self, cell_range: str, action: str = "") -> str:
        return self._spreadsheet_url(f"/values/{quote(cell_range, safe='')}{action}")

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        json: Any = None,
    ) -> dict[str, Any]:
        """Send one Sheets API request, retrying transient failures up to `num_retries` times.

        Retries match googleapiclient's `execute(num_retries=N)`: 429, 5xx and
        rate-limit 403 (`rateLimitExceeded`, `userRateLimitExceeded`) responses
        and connection or timeout errors are retried after sleeping
        `random() * 2**n` seconds before retry `n`; other 4xx responses are not.
        A non-2xx response raises `SheetsApiError`; a connection error left
        after the last retry propagates unchanged.

        A retried request may run twice if Google applied it before failing, so
        only idempotent requests (absolute updates, clears, reads) belong here;
        `values.append` or `appendDimension` would need different handling.
        """
        session = self._get_session()
        for attempt in range(self.num_retries + 1):
            if attempt:
                delay = random.random() * 2**attempt
                self.logger.warning(
                    "Sleeping %.2f seconds before retry %d of %d for %s %s",
                    delay,
                    attempt,
                    self.num_retries,
                    method,
                    url,
                )
                self._sleep(delay)
            last_attempt = attempt == self.num_retries
            try:
                response = session.request(
                    method, url, params=params, json=json, timeout=_REQUEST_TIMEOUT_SECONDS
                )
            except _TRANSIENT_ERRORS:
                if last_attempt:
                    raise
                continue
            if 200 <= response.status_code < 300:
                return response.json() if response.content else {}
            error = SheetsApiError.from_response(response, method=method, url=url)
            if last_attempt or not _is_retryable(error):
                raise error
        raise AssertionError("unreachable")  # pragma: no cover

    def get_sheet_gids(self) -> dict[str, int]:
        """Map each sheet's title to its sheet ID (gid), from the stored sheet properties.

        Only entries with a string title and an integer ID are included.
        """
        gids: dict[str, int] = {}
        for entry in self._get_sheet_metadata().get("sheets", []):
            props = entry.get("properties", {})
            title = props.get("title")
            sheet_id = props.get("sheetId")
            if isinstance(title, str) and isinstance(sheet_id, int):
                gids[title] = sheet_id
        return gids

    def get_first_sheet_name(self) -> str:
        """Return the first sheet's title, from the stored sheet properties."""
        return self._get_sheet_metadata().get("sheets", [])[0]["properties"]["title"]

    def find_sheet_id(self, title: str, *, partial: bool = False) -> int | None:
        props = self._find_sheet_properties(title, partial=partial)
        return None if props is None else props.get("sheetId")

    def _find_sheet_properties(self, title: str, *, partial: bool = False) -> dict[str, Any] | None:
        """Find a sheet's properties in the stored copy, refetching once if no sheet matches.

        A copy fetched by this call is not fetched again.
        """
        already_stored = self._sheet_metadata is not None
        props = self._match_sheet_properties(self._get_sheet_metadata(), title, partial=partial)
        if props is None and already_stored:
            props = self._match_sheet_properties(
                self._get_sheet_metadata(refresh=True), title, partial=partial
            )
        return props

    def _get_sheet_metadata(self, *, refresh: bool = False) -> dict[str, Any]:
        """Return the stored sheet properties, fetching them on first need or on refresh."""
        sheet_metadata = self._sheet_metadata
        if sheet_metadata is None or refresh:
            sheet_metadata = self._request(
                "GET", self._spreadsheet_url(), params={"fields": _SHEET_PROPERTIES_FIELDS}
            )
            self._sheet_metadata = sheet_metadata
        return sheet_metadata

    @staticmethod
    def _match_sheet_properties(
        sheet_metadata: dict[str, Any], title: str, *, partial: bool = False
    ) -> dict[str, Any] | None:
        for sheet in sheet_metadata.get("sheets", []):
            props = sheet.get("properties", {})
            sheet_title = props.get("title")
            if not isinstance(sheet_title, str):
                continue
            if (title in sheet_title) if partial else (title == sheet_title):
                return props
        return None

    @staticmethod
    def _column_letters_to_index(column: str) -> int:
        index = 0
        for char in column:
            index = index * 26 + (ord(char) - ord("A") + 1)
        return index

    @classmethod
    def _required_column_count(cls, cell_range: str) -> tuple[str | None, int] | None:
        match = _RANGE_RE.match(cell_range)
        if not match:
            return None
        sheet_name = match.group("sheet")
        end_col = match.group("end") or match.group("start")
        if not end_col:
            return None
        return sheet_name, cls._column_letters_to_index(end_col)

    def _ensure_column_capacity(self, cell_range: str) -> None:
        parsed = self._required_column_count(cell_range)
        if not parsed:
            return
        sheet_name, required_columns = parsed
        if not sheet_name:
            return
        props = self._find_sheet_properties(sheet_name)
        if props is None:
            return
        sheet_id = props.get("sheetId")
        if not isinstance(sheet_id, int):
            return
        grid_props = props.setdefault("gridProperties", {})
        current_columns = int(grid_props.get("columnCount", 0))
        if current_columns >= required_columns:
            return
        body = {
            "requests": [
                {
                    "updateSheetProperties": {
                        "properties": {
                            "sheetId": sheet_id,
                            "gridProperties": {"columnCount": required_columns},
                        },
                        "fields": "gridProperties.columnCount",
                    }
                }
            ]
        }
        self._request("POST", self._spreadsheet_url(":batchUpdate"), json=body)
        # Keep the stored copy in step so later writes skip the resize.
        grid_props["columnCount"] = required_columns
        self.logger.info(
            "Expanded sheet %s columns from %d to %d for range %s",
            sheet_name,
            current_columns,
            required_columns,
            cell_range,
        )

    def write_values(
        self,
        values: list[list[Any]],
        cell_range: str,
        value_input_option: str = "USER_ENTERED",
    ) -> None:
        self._ensure_column_capacity(cell_range)
        body = {"values": values}
        result = self._request(
            "PUT",
            self._values_url(cell_range),
            params={"valueInputOption": value_input_option},
            json=body,
        )
        self.logger.debug("%s cells updated for %s", cell_range, result.get("updatedCells"))

    @classmethod
    def _parse_grid_range(cls, cell_range: str, sheet_id: int) -> dict[str, Any]:
        if "!" not in cell_range:
            raise ValueError(f"cell_range must include a sheet name, got {cell_range!r}")
        _, ref = cell_range.split("!", 1)
        start_ref, _, end_ref = ref.partition(":")
        end_ref = end_ref or start_ref

        start_match = _CELL_REF_RE.match(start_ref)
        end_match = _CELL_REF_RE.match(end_ref)
        if not start_match or not end_match:
            raise ValueError(
                f"cell_range must use A1 notation with explicit row numbers, got {cell_range!r}"
            )

        start_row = int(start_match.group("row"))
        end_row = int(end_match.group("row"))
        return {
            "sheetId": sheet_id,
            "startRowIndex": start_row - 1,
            "endRowIndex": end_row,
            "startColumnIndex": cls._column_letters_to_index(start_match.group("col")) - 1,
            "endColumnIndex": cls._column_letters_to_index(end_match.group("col")),
        }

    def _resolve_grid_range(self, cell_range: str) -> dict[str, Any]:
        if "!" not in cell_range:
            raise ValueError(f"cell_range must include a sheet name, got {cell_range!r}")
        sheet_name = cell_range.split("!", 1)[0]
        sheet_id = self.find_sheet_id(sheet_name)
        if sheet_id is None:
            raise ValueError(f"could not resolve sheetId for sheet {sheet_name!r}")
        return self._parse_grid_range(cell_range, sheet_id)

    @classmethod
    def _resolve_format_grid_without_metadata(
        cls,
        rows: list[list[dict[str, Any]]],
        grid_range: dict[str, Any],
        sheet_name: str,
        cell_range: str,
        format_range: str,
    ) -> dict[str, Any]:
        target_range = format_range if "!" in format_range else f"{sheet_name}!{format_range}"
        format_sheet_name = target_range.split("!", 1)[0]
        format_grid = cls._parse_grid_range(target_range, grid_range["sheetId"])
        if format_sheet_name != sheet_name:
            raise ValueError(
                f"format range {format_range!r} must be on the same sheet as {cell_range!r}"
            )
        return _resolve_format_grid(
            lambda _: format_grid, rows, grid_range, sheet_name, cell_range, format_range
        )

    def write_values_with_format(
        self,
        values: list[list[Any]],
        cell_range: str,
        formats: list[tuple[str, NumberFormat]],
        value_input_option: Literal["USER_ENTERED"] = "USER_ENTERED",
    ) -> None:
        if value_input_option != "USER_ENTERED":
            raise NotImplementedError(
                "write_values_with_format only supports value_input_option='USER_ENTERED'"
            )

        self._ensure_column_capacity(cell_range)
        grid_range = self._resolve_grid_range(cell_range)
        sheet_name = cell_range.split("!", 1)[0]

        rows = [[_value_to_cell_data(value) for value in row] for row in values]

        # updateCells' `fields` mask applies to every cell in `range`, not just
        # the ones populated in `rows` — so values and formats are sent as
        # separate requests (still one batchUpdate round trip) rather than one
        # combined updateCells. Otherwise, a mask covering userEnteredFormat
        # would clear the format on every cell in `cell_range` that isn't in
        # `formats`, wiping out any pre-existing formatting on those cells.
        requests: list[dict[str, Any]] = [
            {
                "updateCells": {
                    "range": grid_range,
                    "rows": [{"values": row} for row in rows],
                    "fields": "userEnteredValue",
                }
            }
        ]
        for format_range, number_format in formats:
            format_grid = self._resolve_format_grid_without_metadata(
                rows,
                grid_range,
                sheet_name,
                cell_range,
                format_range,
            )
            requests.append(
                {
                    "repeatCell": {
                        "range": format_grid,
                        "cell": {
                            "userEnteredFormat": {
                                "numberFormat": {"type": "NUMBER", "pattern": number_format.pattern}
                            }
                        },
                        "fields": "userEnteredFormat.numberFormat",
                    }
                }
            )

        self._request("POST", self._spreadsheet_url(":batchUpdate"), json={"requests": requests})

    def clear_range(self, cell_range: str) -> None:
        result = self._request("POST", self._values_url(cell_range, ":clear"), json={})
        self.logger.debug("Range %s cleared", result.get("clearedRange"))

    def get_values(self, cell_range: str) -> list[list[Any]]:
        result = self._request("GET", self._values_url(cell_range))
        return result.get("values", [])
