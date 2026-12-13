from typing import Any, cast

import pytest

from dfs_common import sheets
from dfs_common.sheets import NumberFormat

SHEET_PROPERTIES_MASK = "sheets.properties(sheetId,title,gridProperties(rowCount,columnCount))"


def test_find_sheet_id_uses_service() -> None:
    class _Sheets:
        def get(self, spreadsheetId, fields=None):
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
        def get(self, spreadsheetId, fields=None):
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
        def get(self, spreadsheetId, fields=None):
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
        def get(self, spreadsheetId, fields=None):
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


class _CountingService:
    """Fake service that counts resource builds and records every request it receives.

    `metadata` is a list of payloads returned by successive metadata `get`
    requests; the last one repeats once the list is exhausted.
    """

    def __init__(self, *metadata):
        self.metadata = list(metadata) or [_sheet_metadata()]
        self.spreadsheets_builds = 0
        self.values_builds = 0
        self.metadata_fields: list[str | None] = []
        self.batch_bodies: list[dict] = []
        self.value_requests: list[tuple[str, dict]] = []

    def spreadsheets(self):
        self.spreadsheets_builds += 1
        service = self

        class _Values:
            def update(self, **kwargs):
                service.value_requests.append(("update", kwargs))
                return _Req({"updatedCells": 1})

            def get(self, **kwargs):
                service.value_requests.append(("get", kwargs))
                return _Req({"values": [["v"]]})

            def clear(self, **kwargs):
                service.value_requests.append(("clear", kwargs))
                return _Req({"clearedRange": kwargs["range"]})

        class _Sheets:
            def get(self, spreadsheetId, fields=None):
                service.metadata_fields.append(fields)
                index = min(len(service.metadata_fields), len(service.metadata)) - 1
                return _Req(service.metadata[index])

            def batchUpdate(self, spreadsheetId, body):
                service.batch_bodies.append(body)
                return _Req({})

            def values(self):
                service.values_builds += 1
                return _Values()

        return _Sheets()


def _resize_requests(service: _CountingService) -> list[dict]:
    return [
        request["updateSheetProperties"]
        for body in service.batch_bodies
        for request in body["requests"]
        if "updateSheetProperties" in request
    ]


def test_client_builds_api_resources_once_across_many_calls() -> None:
    service = _CountingService()
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)

    client.write_values([["x"]], "NBA!A1")
    client.write_values([["y"]], "NBA!B1")
    client.write_values_with_format([["1"]], "NBA!A2:A2", [("A2", NumberFormat.CURRENCY)])
    client.clear_range("NBA!A1")
    assert client.get_values("NBA!A1") == [["v"]]
    client.find_sheet_id("NBA")

    assert service.spreadsheets_builds == 1
    assert service.values_builds == 1
    assert [name for name, _ in service.value_requests] == ["update", "update", "clear", "get"]


def test_client_fetches_masked_sheet_properties_once_across_writes() -> None:
    service = _CountingService()
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)

    client.write_values([["x"]], "NBA!A1")
    client.write_values([["y"]], "NBA!B1:C1")
    client.write_values_with_format([["1"]], "NBA!A2:A2", [("A2", NumberFormat.CURRENCY)])
    assert client.find_sheet_id("NBA") == 7

    assert service.metadata_fields == [SHEET_PROPERTIES_MASK]


def test_read_only_client_makes_no_metadata_request() -> None:
    service = _CountingService()
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)

    client.get_values("NBA!A1:B2")
    client.get_values("NBA!C1")

    assert service.metadata_fields == []


def test_second_write_needing_the_same_width_does_not_resize_again() -> None:
    service = _CountingService(_sheet_metadata(column_count=25))
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)

    client.write_values([["x"]], "NBA!AA4:AM11")
    client.write_values([["y"]], "NBA!AB1:AM2")
    client.write_values_with_format([["1"]], "NBA!AM1:AM1", [])

    resizes = _resize_requests(service)
    assert len(resizes) == 1
    assert resizes[0]["properties"] == {"sheetId": 7, "gridProperties": {"columnCount": 39}}
    assert len(service.metadata_fields) == 1


def test_find_sheet_id_refetches_once_for_a_sheet_added_later() -> None:
    added_later = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 7}},
            {"properties": {"title": "NBA Live", "sheetId": 12}},
        ]
    }
    service = _CountingService(_sheet_metadata(), added_later)
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)

    assert client.find_sheet_id("NBA") == 7
    assert client.find_sheet_id("Live", partial=True) == 12
    assert client.find_sheet_id("NBA Live") == 12

    assert service.metadata_fields == [SHEET_PROPERTIES_MASK] * 2


def test_find_sheet_id_returns_none_after_a_single_refetch() -> None:
    service = _CountingService()
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)
    client.find_sheet_id("NBA")

    assert client.find_sheet_id("NFL") is None
    assert len(service.metadata_fields) == 2


def test_find_sheet_id_does_not_refetch_a_copy_it_just_fetched() -> None:
    service = _CountingService()
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)

    assert client.find_sheet_id("NFL") is None
    assert len(service.metadata_fields) == 1


def test_write_values_with_format_finds_a_sheet_added_after_first_read() -> None:
    added_later = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 7}},
            {"properties": {"title": "NFL", "sheetId": 8}},
        ]
    }
    service = _CountingService(_sheet_metadata(), added_later)
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)
    client.find_sheet_id("NBA")

    client.write_values_with_format([["x"]], "NFL!A1:A1", [])

    update_cells = service.batch_bodies[-1]["requests"][0]["updateCells"]
    assert update_cells["range"]["sheetId"] == 8


def test_write_values_widens_a_sheet_added_after_first_read() -> None:
    added_later = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 7}},
            {
                "properties": {
                    "title": "NFL",
                    "sheetId": 8,
                    "gridProperties": {"columnCount": 26},
                }
            },
        ]
    }
    service = _CountingService(_sheet_metadata(), added_later)
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)
    client.find_sheet_id("NBA")

    client.write_values([["x"]], "NFL!A1:AD1")

    resizes = _resize_requests(service)
    assert [resize["properties"] for resize in resizes] == [
        {"sheetId": 8, "gridProperties": {"columnCount": 30}}
    ]
    assert len(service.metadata_fields) == 2


def test_number_format_pinned_patterns() -> None:
    assert NumberFormat.CURRENCY.pattern == "$#,##0"
    assert NumberFormat.PERCENT.pattern == "0.00%"
    assert NumberFormat.DECIMAL(1).pattern == "0.0"
    assert NumberFormat.DECIMAL(0).pattern == "0"


def _write_values_with_format_batch_requests(values, cell_range, formats):
    """Drive write_values_with_format and return the requests from its single batchUpdate call."""
    calls = {"batch": []}

    class _Sheets:
        def get(self, spreadsheetId, fields=None):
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
        def get(self, spreadsheetId, fields=None):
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
        def get(self, spreadsheetId, fields=None):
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
        def get(self, spreadsheetId, fields=None):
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
        def get(self, spreadsheetId, fields=None):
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
        def get(self, spreadsheetId, fields=None):
            return _Req({"sheets": []})

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    client = sheets.SheetClient(spreadsheet_id="abc", service=_Service())

    with pytest.raises(ValueError, match="could not resolve sheetId"):
        client.write_values_with_format([["x"]], "NBA!A1:A1", [])


def test_write_values_with_format_raises_when_format_range_outside_values() -> None:
    class _Sheets:
        def get(self, spreadsheetId, fields=None):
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
