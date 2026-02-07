from dfs_common.sheets import get_first_sheet_name, get_sheet_gids, normalize_range


class FakeGetRequest:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload


class FakeSpreadsheets:
    def __init__(self, payload):
        self.payload = payload

    def get(self, spreadsheetId):
        return FakeGetRequest(self.payload)


class FakeService:
    def __init__(self, payload):
        self.payload = payload

    def spreadsheets(self):
        return FakeSpreadsheets(self.payload)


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
