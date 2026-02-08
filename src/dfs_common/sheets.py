import logging
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build

DEFAULT_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

CredentialsProvider = Callable[[], Any]
_RANGE_RE = re.compile(r"^(?:(?P<sheet>[^!]+)!)?(?P<start>[A-Z]+)\d*(?::(?P<end>[A-Z]+)\d*)?$")


def normalize_range(cell_range: str, sheet_name: str | None) -> str:
    if "!" in cell_range or not sheet_name:
        return cell_range
    return f"{sheet_name}!{cell_range}"


def get_sheet_gids(service: Any, spreadsheet_id: str) -> dict[str, int]:
    sheet_metadata = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    sheets = sheet_metadata.get("sheets", [])
    gids: dict[str, int] = {}
    for entry in sheets:
        props = entry.get("properties", {})
        title = props.get("title")
        sheet_id = props.get("sheetId")
        if isinstance(title, str) and isinstance(sheet_id, int):
            gids[title] = sheet_id
    return gids


def get_first_sheet_name(service: Any, spreadsheet_id: str) -> str:
    sheet_metadata = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    return sheet_metadata.get("sheets", [])[0]["properties"]["title"]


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
        return build("sheets", "v4", credentials=credentials, cache_discovery=False)

    return _provider


class SheetClient:
    def __init__(
        self,
        spreadsheet_id: str,
        *,
        service: Any | None = None,
        credentials_provider: CredentialsProvider | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.spreadsheet_id = spreadsheet_id
        self.logger = logger or logging.getLogger(__name__)
        self._service = service
        self._credentials_provider = credentials_provider

    @property
    def service(self) -> Any:
        if self._service is None:
            if self._credentials_provider is None:
                raise RuntimeError("No Sheets service or credentials provider configured")
            self._service = self._credentials_provider()
        return self._service

    def find_sheet_id(self, title: str, *, partial: bool = False) -> int | None:
        sheet_metadata = (
            self.service.spreadsheets().get(spreadsheetId=self.spreadsheet_id).execute()
        )
        for sheet in sheet_metadata.get("sheets", []):
            sheet_title = sheet["properties"]["title"]
            if partial:
                if title in sheet_title:
                    return sheet["properties"]["sheetId"]
            elif title == sheet_title:
                return sheet["properties"]["sheetId"]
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
        spreadsheets_api = self.service.spreadsheets()
        if not hasattr(spreadsheets_api, "get") or not hasattr(
            spreadsheets_api, "batchUpdate"
        ):
            return
        sheet_metadata = (
            spreadsheets_api.get(spreadsheetId=self.spreadsheet_id).execute()
        )
        for sheet in sheet_metadata.get("sheets", []):
            props = sheet.get("properties", {})
            if props.get("title") != sheet_name:
                continue
            sheet_id = props.get("sheetId")
            if not isinstance(sheet_id, int):
                return
            grid_props = props.get("gridProperties", {})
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
            spreadsheets_api.batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body=body,
            ).execute()
            self.logger.info(
                "Expanded sheet %s columns from %d to %d for range %s",
                sheet_name,
                current_columns,
                required_columns,
                cell_range,
            )
            return

    def write_values(
        self,
        values: list[list[Any]],
        cell_range: str,
        value_input_option: str = "USER_ENTERED",
    ) -> None:
        self._ensure_column_capacity(cell_range)
        body = {"values": values}
        result = (
            self.service.spreadsheets()
            .values()
            .update(
                spreadsheetId=self.spreadsheet_id,
                range=cell_range,
                valueInputOption=value_input_option,
                body=body,
            )
            .execute()
        )
        self.logger.debug("%s cells updated for %s", cell_range, result.get("updatedCells"))

    def clear_range(self, cell_range: str) -> None:
        result = (
            self.service.spreadsheets()
            .values()
            .clear(
                spreadsheetId=self.spreadsheet_id,
                range=cell_range,
                body={},
            )
            .execute()
        )
        self.logger.debug("Range %s cleared", result.get("clearedRange"))

    def get_values(self, cell_range: str) -> list[list[Any]]:
        result = (
            self.service.spreadsheets()
            .values()
            .get(spreadsheetId=self.spreadsheet_id, range=cell_range)
            .execute()
        )
        return result.get("values", [])
