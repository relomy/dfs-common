"""SheetClient num_retries: transient Sheets API errors are retried when enabled."""

from typing import Any

import pytest
from googleapiclient.errors import HttpError
from googleapiclient.http import HttpMockSequence, HttpRequest
from googleapiclient.model import JsonModel

from dfs_common import sheets
from dfs_common.sheets import NumberFormat

_BAD_GATEWAY = ({"status": "502"}, b'{"error": {"code": 502, "message": "Bad Gateway"}}')
_UPDATED = ({"status": "200"}, b'{"updatedCells": 1}')


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record backoff sleeps instead of sleeping; pin jitter to its maximum (1.0)."""
    recorded: list[float] = []
    monkeypatch.setattr("time.sleep", recorded.append)
    monkeypatch.setattr("random.random", lambda: 1.0)
    return recorded


def _real_update_service(responses: list[tuple[dict[str, str], bytes]]) -> Any:
    """A service whose values().update() returns a real googleapiclient HttpRequest."""
    http = HttpMockSequence(responses)

    class _Values:
        def update(self, **kwargs):
            return HttpRequest(
                http,
                JsonModel().response,
                "https://sheets.googleapis.com/v4/spreadsheets/abc/values/NBA!A1",
                method="PUT",
            )

    class _Sheets:
        def values(self):
            return _Values()

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    return _Service()


def test_write_values_retries_a_transient_502_when_num_retries_is_set(sleeps: list[float]) -> None:
    service = _real_update_service([_BAD_GATEWAY, _UPDATED])
    client = sheets.SheetClient(spreadsheet_id="abc", service=service, num_retries=3)

    client.write_values([["x"]], "A1")

    assert sleeps == [2.0]


def test_write_values_raises_on_502_by_default(sleeps: list[float]) -> None:
    service = _real_update_service([_BAD_GATEWAY, _UPDATED])
    client = sheets.SheetClient(spreadsheet_id="abc", service=service)

    with pytest.raises(HttpError) as excinfo:
        client.write_values([["x"]], "A1")

    assert excinfo.value.status_code == 502
    assert sleeps == []


def test_write_values_raises_once_retries_are_exhausted(sleeps: list[float]) -> None:
    service = _real_update_service([_BAD_GATEWAY] * 3)
    client = sheets.SheetClient(spreadsheet_id="abc", service=service, num_retries=2)

    with pytest.raises(HttpError):
        client.write_values([["x"]], "A1")

    assert sleeps == [2.0, 4.0]


def test_negative_num_retries_is_rejected() -> None:
    with pytest.raises(ValueError, match="num_retries"):
        sheets.SheetClient(spreadsheet_id="abc", service=object(), num_retries=-1)


class _RecordingReq:
    def __init__(self, name: str, payload: dict[str, Any], calls: list[tuple[str, dict[str, Any]]]):
        self.name = name
        self.payload = payload
        self.calls = calls

    def execute(self, **kwargs):
        self.calls.append((self.name, kwargs))
        return self.payload


def _recording_service(calls: list[tuple[str, dict[str, Any]]]) -> Any:
    metadata = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 7, "gridProperties": {"columnCount": 1}}}
        ]
    }

    class _Values:
        def update(self, **kwargs):
            return _RecordingReq("values.update", {}, calls)

        def clear(self, **kwargs):
            return _RecordingReq("values.clear", {}, calls)

        def get(self, **kwargs):
            return _RecordingReq("values.get", {"values": [["v"]]}, calls)

    class _Sheets:
        def get(self, spreadsheetId, fields=None):
            return _RecordingReq("get", metadata, calls)

        def batchUpdate(self, spreadsheetId, body):
            return _RecordingReq("batchUpdate", {}, calls)

        def values(self):
            return _Values()

    class _Service:
        def spreadsheets(self):
            return _Sheets()

    return _Service()


def _exercise_every_client_call(client: sheets.SheetClient) -> None:
    client.find_sheet_id("NBA")
    client.write_values([["x", "y"]], "NBA!A1:B1")  # metadata get, column expansion, update
    client.write_values_with_format([["1"]], "NBA!A1:A1", [("A1", NumberFormat.CURRENCY)])
    client.clear_range("NBA!A1")
    client.get_values("NBA!A1")


def test_every_client_call_passes_num_retries_only_when_set() -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    _exercise_every_client_call(
        sheets.SheetClient(spreadsheet_id="abc", service=_recording_service(calls))
    )
    names = {name for name, _ in calls}

    retrying: list[tuple[str, dict[str, Any]]] = []
    _exercise_every_client_call(
        sheets.SheetClient(
            spreadsheet_id="abc", service=_recording_service(retrying), num_retries=4
        )
    )

    assert names == {"get", "batchUpdate", "values.update", "values.clear", "values.get"}
    assert all(kwargs == {} for _, kwargs in calls)
    assert [name for name, _ in retrying] == [name for name, _ in calls]
    assert all(kwargs == {"num_retries": 4} for _, kwargs in retrying)
