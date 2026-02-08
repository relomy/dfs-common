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


def test_write_values_expands_sheet_columns_when_range_exceeds_grid() -> None:
    calls = {"batch": None, "update": None}

    class _Req:
        def __init__(self, payload):
            self.payload = payload

        def execute(self):
            return self.payload

    class _Values:
        def update(self, **kwargs):
            calls["update"] = kwargs
            return _Req({"updatedCells": 1, "updatedRange": kwargs["range"]})

    class _Sheets:
        def get(self, spreadsheetId):
            return _Req(
                {
                    "sheets": [
                        {
                            "properties": {
                                "title": "PGAWeekend",
                                "sheetId": 7,
                                "gridProperties": {"columnCount": 25},
                            }
                        }
                    ]
                }
            )

        def batchUpdate(self, spreadsheetId, body):
            calls["batch"] = {"spreadsheetId": spreadsheetId, "body": body}
            return _Req({})

        def values(self):
            return _Values()

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())
    client.write_values([["x"]], "PGAWeekend!AA4:AM11")

    assert calls["batch"] is not None
    request = calls["batch"]["body"]["requests"][0]["updateSheetProperties"]
    assert request["properties"]["sheetId"] == 7
    assert request["properties"]["gridProperties"]["columnCount"] == 39
    assert request["fields"] == "gridProperties.columnCount"


def test_write_values_skips_expand_when_grid_is_large_enough() -> None:
    calls = {"batch": 0}

    class _Req:
        def __init__(self, payload):
            self.payload = payload

        def execute(self):
            return self.payload

    class _Values:
        def update(self, **kwargs):
            return _Req({"updatedCells": 1, "updatedRange": kwargs["range"]})

    class _Sheets:
        def get(self, spreadsheetId):
            return _Req(
                {
                    "sheets": [
                        {
                            "properties": {
                                "title": "PGAWeekend",
                                "sheetId": 7,
                                "gridProperties": {"columnCount": 60},
                            }
                        }
                    ]
                }
            )

        def batchUpdate(self, spreadsheetId, body):
            calls["batch"] += 1
            return _Req({})

        def values(self):
            return _Values()

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())
    client.write_values([["x"]], "PGAWeekend!AA4:AM11")

    assert calls["batch"] == 0
