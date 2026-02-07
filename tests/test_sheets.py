import pytest

from dfs_common import sheets


def test_find_sheet_id_uses_service() -> None:
    class _Sheets:
        def get(self, spreadsheetId):
            return self

        def execute(self):
            return {"sheets": [{"properties": {"title": "NBA", "sheetId": 99}}]}

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())
    assert client.find_sheet_id("NBA") == 99


def test_find_sheet_id_supports_partial_match() -> None:
    class _Sheets:
        def get(self, spreadsheetId):
            return self

        def execute(self):
            return {"sheets": [{"properties": {"title": "NBA Main", "sheetId": 101}}]}

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())
    assert client.find_sheet_id("NBA", partial=True) == 101


def test_write_values_uses_user_entered() -> None:
    calls = {}

    class _Values:
        def update(self, **kwargs):
            calls.update(kwargs)
            return self

        def execute(self):
            return {"updatedCells": 3, "updatedRange": "Sheet1!A1"}

    class _Sheets:
        def values(self):
            return _Values()

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())
    client.write_values([["a"]], "Sheet1!A1")
    assert calls["valueInputOption"] == "USER_ENTERED"


def test_service_account_provider_requires_credentials(tmp_path) -> None:
    provider = sheets.service_account_provider(str(tmp_path / "missing.json"))

    with pytest.raises(FileNotFoundError, match="client secret"):
        provider()
