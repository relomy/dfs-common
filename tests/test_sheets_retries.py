"""SheetClient num_retries and errors: transient failures retry, others raise SheetsApiError."""

import pytest
import requests
from sheets_fakes import BASE, FakeResponse, FakeSession, error_response, sheet_metadata

from dfs_common import sheets
from dfs_common.sheets import NumberFormat, SheetsApiError

_OK = FakeResponse(200, {"values": [["ok"]]})


def _client(session: FakeSession, sleeps: list[float], num_retries: int) -> sheets.SheetClient:
    return sheets.SheetClient(
        spreadsheet_id="abc", session=session, num_retries=num_retries, sleep=sleeps.append
    )


def _assert_backoff(sleeps: list[float]) -> None:
    """Retry n waits between 0 and 2**n seconds (googleapiclient's jittered backoff)."""
    for n, delay in enumerate(sleeps, start=1):
        assert 0 <= delay <= 2**n


@pytest.mark.parametrize(
    "transient",
    [
        error_response(429, "Quota exceeded", "rateLimitExceeded"),
        error_response(503, "The service is currently unavailable.", "backendError"),
        error_response(500, "Internal error encountered.", "backendError"),
        requests.ConnectionError("connection reset"),
        requests.ReadTimeout("read timed out"),
        requests.exceptions.ChunkedEncodingError("connection dropped mid-response"),
    ],
    ids=["429", "503", "500", "connection-error", "timeout", "dropped-mid-response"],
)
def test_transient_failure_is_retried_when_num_retries_is_set(transient) -> None:
    session = FakeSession(queue=[transient, _OK])
    sleeps: list[float] = []

    assert _client(session, sleeps, num_retries=3).get_values("A1") == [["ok"]]

    assert len(session.calls) == 2
    assert session.calls[0] == session.calls[1]
    assert len(sleeps) == 1
    _assert_backoff(sleeps)


@pytest.mark.parametrize(
    ("status", "reason"), [(400, "badRequest"), (404, "notFound"), (403, "forbidden")]
)
def test_client_errors_are_not_retried(status: int, reason: str) -> None:
    session = FakeSession(queue=[error_response(status, "Nope", reason), _OK])
    sleeps: list[float] = []

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, sleeps, num_retries=3).get_values("A1")

    assert excinfo.value.status == status
    assert excinfo.value.reason == reason
    assert len(session.calls) == 1
    assert sleeps == []


@pytest.mark.parametrize("reason", ["rateLimitExceeded", "userRateLimitExceeded"])
def test_rate_limit_403_is_retried_then_succeeds(reason: str) -> None:
    session = FakeSession(queue=[error_response(403, "Rate limit exceeded", reason), _OK])
    sleeps: list[float] = []

    assert _client(session, sleeps, num_retries=3).get_values("A1") == [["ok"]]

    assert len(session.calls) == 2
    assert len(sleeps) == 1


def test_403_with_another_reason_is_not_retried() -> None:
    message = "The caller does not have permission"
    session = FakeSession(queue=[error_response(403, message, "forbidden"), _OK])
    sleeps: list[float] = []

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, sleeps, num_retries=3).get_values("A1")

    assert (excinfo.value.status, excinfo.value.reason) == (403, "forbidden")
    assert len(session.calls) == 1
    assert sleeps == []


def test_transient_failure_raises_without_retry_by_default() -> None:
    session = FakeSession(queue=[error_response(502, "Bad Gateway", "backendError"), _OK])
    sleeps: list[float] = []

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, sleeps, num_retries=0).get_values("A1")

    assert excinfo.value.status == 502
    assert len(session.calls) == 1
    assert sleeps == []


def test_last_transient_response_raises_once_retries_are_exhausted() -> None:
    session = FakeSession(queue=[error_response(503, "Unavailable", "backendError")] * 3 + [_OK])
    sleeps: list[float] = []

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, sleeps, num_retries=2).get_values("A1")

    assert excinfo.value.status == 503
    assert len(session.calls) == 3
    assert len(sleeps) == 2
    _assert_backoff(sleeps)


def test_connection_error_propagates_once_retries_are_exhausted() -> None:
    session = FakeSession(queue=[requests.ConnectionError("down")] * 2 + [_OK])
    sleeps: list[float] = []

    with pytest.raises(requests.ConnectionError):
        _client(session, sleeps, num_retries=1).get_values("A1")

    assert len(session.calls) == 2
    assert len(sleeps) == 1


def test_backoff_grows_exponentially_with_full_jitter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("random.random", lambda: 1.0)
    session = FakeSession(queue=[error_response(503, "Unavailable", "backendError")] * 3)
    sleeps: list[float] = []

    with pytest.raises(SheetsApiError):
        _client(session, sleeps, num_retries=2).get_values("A1")

    assert sleeps == [2.0, 4.0]


def test_api_error_carries_status_reason_and_googles_message() -> None:
    message = "Unable to parse range: Missing!A1"
    session = FakeSession(queue=[error_response(400, message, "badRequest")])
    sleeps: list[float] = []

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, sleeps, num_retries=0).get_values("Missing!A1")

    error = excinfo.value
    assert (error.status, error.reason, error.message) == (400, "badRequest", message)
    assert error.method == "GET"
    assert error.url == f"{BASE}/values/Missing%21A1"
    assert "400" in str(error)
    assert message in str(error)


def test_api_error_reason_falls_back_to_the_error_status() -> None:
    body = {"error": {"code": 400, "message": "Bad range", "status": "INVALID_ARGUMENT"}}
    session = FakeSession(queue=[FakeResponse(400, body)])

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, [], num_retries=0).get_values("A1")

    assert (excinfo.value.reason, excinfo.value.message) == ("INVALID_ARGUMENT", "Bad range")


def test_api_error_falls_back_to_the_raw_body_when_error_is_a_string() -> None:
    session = FakeSession(queue=[FakeResponse(400, body=b'{"error": "invalid_grant"}')])

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, [], num_retries=0).get_values("A1")

    assert (excinfo.value.status, excinfo.value.reason) == (400, "")
    assert excinfo.value.message == '{"error": "invalid_grant"}'


def test_api_error_has_no_reason_when_errors_entries_are_not_objects() -> None:
    body = {"error": {"code": 403, "message": "Denied", "errors": ["forbidden"]}}
    session = FakeSession(queue=[FakeResponse(403, body)])

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, [], num_retries=3).get_values("A1")

    assert (excinfo.value.status, excinfo.value.reason) == (403, "")
    assert excinfo.value.message == "Denied"
    assert len(session.calls) == 1


def test_api_error_falls_back_to_the_raw_body_when_it_is_not_json() -> None:
    session = FakeSession(queue=[FakeResponse(502, body=b"<html>Bad Gateway</html>")])

    with pytest.raises(SheetsApiError) as excinfo:
        _client(session, [], num_retries=0).get_values("A1")

    assert (excinfo.value.status, excinfo.value.reason) == (502, "")
    assert excinfo.value.message == "<html>Bad Gateway</html>"


def test_every_request_has_a_timeout_so_a_stalled_call_fails() -> None:
    session = FakeSession()
    client = _client(session, [], num_retries=0)

    client.write_values([["x"]], "NBA!A1")
    client.get_values("NBA!A1")

    assert len(session.timeouts) == 3
    assert all(timeout == 60 for timeout in session.timeouts)


def test_negative_num_retries_is_rejected() -> None:
    with pytest.raises(ValueError, match="num_retries"):
        sheets.SheetClient(spreadsheet_id="abc", session=FakeSession(), num_retries=-1)


class FlakySession(FakeSession):
    """Answers every first send of a request with a 503, so each request is sent twice."""

    def request(self, method, url, params=None, json=None, timeout=None):
        if len(self.calls) % 2 == 0:
            self.queue.insert(0, error_response(503, "Unavailable", "backendError"))
        return super().request(method, url, params, json, timeout)


def test_every_client_call_retries_a_transient_failure() -> None:
    """Each request kind (metadata, resize, update, format batch, clear, get) retries."""
    session = FlakySession(sheet_metadata(column_count=1))
    client = sheets.SheetClient(
        spreadsheet_id="abc", session=session, num_retries=1, sleep=lambda _: None
    )

    client.write_values([["x", "y"]], "NBA!A1:B1")  # metadata get, column expansion, update
    client.write_values_with_format([["1"]], "NBA!A1:A1", [("A1", NumberFormat.CURRENCY)])
    client.clear_range("NBA!A1")
    assert client.get_values("NBA!A1") == [["v"]]

    first_tries, retries = session.calls[::2], session.calls[1::2]
    assert retries == first_tries
    assert [(call.method, call.url.removeprefix(BASE)) for call in first_tries] == [
        ("GET", ""),
        ("POST", ":batchUpdate"),
        ("PUT", "/values/NBA%21A1%3AB1"),
        ("POST", ":batchUpdate"),
        ("POST", "/values/NBA%21A1:clear"),
        ("GET", "/values/NBA%21A1"),
    ]
