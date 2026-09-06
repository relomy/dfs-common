from typing import Any, cast

import pytest

from dfs_common import sheets
from dfs_common.sheets import NumberFormat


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


class _Req:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload


def _sheet_metadata(sheet_id=7, title="NBA", column_count=60):
    return {
        "sheets": [
            {
                "properties": {
                    "title": title,
                    "sheetId": sheet_id,
                    "gridProperties": {"columnCount": column_count},
                }
            }
        ]
    }


def test_number_format_pinned_patterns() -> None:
    assert NumberFormat.CURRENCY.pattern == "$#,##0"
    assert NumberFormat.PERCENT.pattern == "0.00%"
    assert NumberFormat.DECIMAL(1).pattern == "0.0"
    assert NumberFormat.DECIMAL(0).pattern == "0"


def _write_values_with_format_batch_requests(values, cell_range, formats):
    """Drive write_values_with_format and return the requests from its single batchUpdate call."""
    calls = {"batch": []}

    class _Sheets:
        def get(self, spreadsheetId):
            return _Req(_sheet_metadata())

        def batchUpdate(self, spreadsheetId, body):
            calls["batch"].append({"spreadsheetId": spreadsheetId, "body": body})
            return _Req({})

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())
    client.write_values_with_format(values, cell_range, formats)

    assert len(calls["batch"]) == 1
    return calls["batch"][0]["body"]["requests"]


def test_write_values_with_format_reads_sheet_metadata_once_for_multiple_formats() -> None:
    calls = {"metadata": 0}

    class _Sheets:
        def get(self, spreadsheetId):
            calls["metadata"] += 1
            return _Req(_sheet_metadata())

        def batchUpdate(self, spreadsheetId, body):
            return _Req({})

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())
    client.write_values_with_format(
        [["Alice", 100, 0.5]],
        "NBA!A2:C2",
        [("NBA!B2", NumberFormat.CURRENCY), ("C2", NumberFormat.PERCENT)],
    )

    assert calls["metadata"] == 1


def test_write_values_with_format_rejects_cross_sheet_format_range() -> None:
    metadata = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 7}},
            {"properties": {"title": "NFL", "sheetId": 8}},
        ]
    }

    class _Sheets:
        def get(self, spreadsheetId):
            return _Req(metadata)

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())

    with pytest.raises(ValueError, match="same sheet"):
        client.write_values_with_format(
            [["Alice"]], "NBA!A2:A2", [("NFL!A2", NumberFormat.CURRENCY)]
        )


def test_write_values_with_format_sends_single_batch_update() -> None:
    # One batchUpdate call (one API round trip), but two requests within it:
    # values are written with a fields mask that never mentions format, and
    # the format is applied to just the target cell via a separate repeatCell
    # request — so cells outside `formats` never have their format touched.
    requests = _write_values_with_format_batch_requests(
        [["Alice", 100]],
        "NBA!A2:B2",
        [("B2", NumberFormat.CURRENCY)],
    )
    assert len(requests) == 2

    update_cells = requests[0]["updateCells"]
    assert update_cells["range"] == {
        "sheetId": 7,
        "startRowIndex": 1,
        "endRowIndex": 2,
        "startColumnIndex": 0,
        "endColumnIndex": 2,
    }
    assert update_cells["fields"] == "userEnteredValue"

    name_cell, salary_cell = update_cells["rows"][0]["values"]
    assert name_cell == {"userEnteredValue": {"stringValue": "Alice"}}
    assert salary_cell == {"userEnteredValue": {"numberValue": 100}}


def test_write_values_with_format_scopes_format_to_a_repeat_cell_request() -> None:
    requests = _write_values_with_format_batch_requests(
        [["Alice", 100]],
        "NBA!A2:B2",
        [("B2", NumberFormat.CURRENCY)],
    )

    update_cells = requests[0]["updateCells"]
    name_cell, salary_cell = update_cells["rows"][0]["values"]
    assert "userEnteredFormat" not in name_cell
    assert "userEnteredFormat" not in salary_cell

    repeat_cell = requests[1]["repeatCell"]
    assert repeat_cell["range"] == {
        "sheetId": 7,
        "startRowIndex": 1,
        "endRowIndex": 2,
        "startColumnIndex": 1,
        "endColumnIndex": 2,
    }
    assert repeat_cell["fields"] == "userEnteredFormat.numberFormat"
    assert repeat_cell["cell"] == {
        "userEnteredFormat": {"numberFormat": {"type": "NUMBER", "pattern": "$#,##0"}}
    }


def test_write_values_with_format_coerces_str_int_float_and_empty() -> None:
    class _Sheets:
        def get(self, spreadsheetId):
            return _Req(_sheet_metadata())

        def batchUpdate(self, spreadsheetId, body):
            self.last_body = body
            return _Req({})

    class _Service:
        def __init__(self):
            self.sheets_api = _Sheets()

        def spreadsheets(self):
            return self.sheets_api

    service = _Service()
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)
    client.write_values_with_format([["", 1, 2.5, "x"]], "NBA!A1:D1", [])

    row = service.sheets_api.last_body["requests"][0]["updateCells"]["rows"][0]["values"]
    assert row[0] == {"userEnteredValue": {"stringValue": ""}}
    assert row[1] == {"userEnteredValue": {"numberValue": 1}}
    assert row[2] == {"userEnteredValue": {"numberValue": 2.5}}
    assert row[3] == {"userEnteredValue": {"stringValue": "x"}}


def test_write_values_with_format_fields_omit_number_format_when_no_formats() -> None:
    class _Sheets:
        def get(self, spreadsheetId):
            return _Req(_sheet_metadata())

        def batchUpdate(self, spreadsheetId, body):
            self.last_body = body
            return _Req({})

    class _Service:
        def __init__(self):
            self.sheets_api = _Sheets()

        def spreadsheets(self):
            return self.sheets_api

    service = _Service()
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)
    client.write_values_with_format([["x"]], "NBA!A1:A1", [])

    request = service.sheets_api.last_body["requests"][0]["updateCells"]
    assert request["fields"] == "userEnteredValue"


def test_write_values_with_format_raises_when_sheet_not_found() -> None:
    class _Sheets:
        def get(self, spreadsheetId):
            return _Req({"sheets": []})

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())

    with pytest.raises(ValueError, match="could not resolve sheetId"):
        client.write_values_with_format([["x"]], "NBA!A1:A1", [])


def test_write_values_with_format_raises_when_format_range_outside_values() -> None:
    class _Sheets:
        def get(self, spreadsheetId):
            return _Req(_sheet_metadata())

        def batchUpdate(self, spreadsheetId, body):
            return _Req({})

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())

    with pytest.raises(ValueError, match="must be within"):
        client.write_values_with_format(
            [["Alice"]],
            "NBA!A1:A1",
            [("B1", NumberFormat.CURRENCY)],
        )


def test_write_values_with_format_rejects_non_user_entered_input_option() -> None:
    client = sheets.SheetClient(spreadsheet_id="abc", service=object())

    # Simulates a caller that bypasses the Literal type (e.g. a dynamically
    # loaded value); the runtime guard still has to catch it.
    untyped_option = cast(Any, "RAW")
    with pytest.raises(NotImplementedError):
        client.write_values_with_format([["x"]], "NBA!A1:A1", [], value_input_option=untyped_option)
