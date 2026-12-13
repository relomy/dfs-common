from dfs_common.sheets import get_first_sheet_name, get_sheet_gids, normalize_range

SHEET_PROPERTIES_MASK = "sheets.properties(sheetId,title,gridProperties(rowCount,columnCount))"


class FakeGetRequest:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload


class FakeSpreadsheets:
    def __init__(self, service):
        self.service = service

    def get(self, spreadsheetId, fields=None):
        self.service.metadata_fields.append(fields)
        return FakeGetRequest(self.service.payload)


class FakeService:
    def __init__(self, payload):
        self.payload = payload
        self.metadata_fields: list[str | None] = []

    def spreadsheets(self):
        return FakeSpreadsheets(self)


def test_normalize_range_prefixes_sheet_name():
    assert normalize_range("A1:B2", "Sheet1") == "Sheet1!A1:B2"
    assert normalize_range("Sheet1!A1:B2", "Sheet1") == "Sheet1!A1:B2"


def test_get_sheet_gids_filters_entries():
    payload = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 10}},
            {"properties": {"title": 123, "sheetId": "bad"}},
        ]
    }
    service = FakeService(payload)

    gids = get_sheet_gids(service, "sheet")

    assert gids == {"NBA": 10}


def test_get_first_sheet_name():
    payload = {"sheets": [{"properties": {"title": "SheetOne"}}]}
    service = FakeService(payload)

    assert get_first_sheet_name(service, "sheet") == "SheetOne"


def test_helpers_request_only_sheet_properties():
    service = FakeService({"sheets": [{"properties": {"title": "NBA", "sheetId": 10}}]})

    get_sheet_gids(service, "sheet")
    get_first_sheet_name(service, "sheet")

    assert service.metadata_fields == [SHEET_PROPERTIES_MASK] * 2
