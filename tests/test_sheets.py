from typing import Any, cast

import pytest
from google.auth.transport.requests import AuthorizedSession
from sheets_fakes import (
    BASE,
    SHEET_PROPERTIES_MASK,
    Call,
    FakeResponse,
    FakeSession,
    sheet_metadata,
)

from dfs_common import sheets
from dfs_common.sheets import NumberFormat

METADATA_GET = Call("GET", BASE, {"fields": SHEET_PROPERTIES_MASK}, None)


def _client(session: FakeSession) -> sheets.SheetClient:
    return sheets.SheetClient(spreadsheet_id="abc", session=session)


# --- request shapes and results ---------------------------------------------


def test_write_values_puts_values_with_user_entered_input() -> None:
    session = FakeSession()

    _client(session).write_values([["a", 1]], "NBA!A1:B1")

    assert session.calls == [
        METADATA_GET,
        Call(
            "PUT",
            f"{BASE}/values/NBA%21A1%3AB1",
            {"valueInputOption": "USER_ENTERED"},
            {"values": [["a", 1]]},
        ),
    ]


def test_write_values_passes_a_raw_input_option_through() -> None:
    session = FakeSession()

    _client(session).write_values([["=1"]], "A1", value_input_option="RAW")

    assert session.calls == [
        Call("PUT", f"{BASE}/values/A1", {"valueInputOption": "RAW"}, {"values": [["=1"]]})
    ]


def test_get_values_returns_the_rows_of_the_range() -> None:
    session = FakeSession(queue=[FakeResponse(200, {"values": [["a", "b"], ["c"]]})])

    assert _client(session).get_values("NBA!A1:B2") == [["a", "b"], ["c"]]
    assert session.calls == [Call("GET", f"{BASE}/values/NBA%21A1%3AB2", None, None)]


def test_get_values_returns_an_empty_list_for_an_empty_range() -> None:
    session = FakeSession(queue=[FakeResponse(200, {"range": "NBA!A1:B2"})])

    assert _client(session).get_values("NBA!A1:B2") == []


def test_clear_range_posts_an_empty_body_to_clear() -> None:
    session = FakeSession()

    _client(session).clear_range("NBA!A1:C9")

    assert session.calls == [Call("POST", f"{BASE}/values/NBA%21A1%3AC9:clear", None, {})]


def test_sheet_names_with_spaces_and_quotes_are_percent_encoded() -> None:
    session = FakeSession()

    _client(session).get_values("'NBA Live'!A1")

    assert session.calls[0].url == f"{BASE}/values/%27NBA%20Live%27%21A1"


def test_find_sheet_id_requests_only_sheet_properties() -> None:
    session = FakeSession(sheet_metadata(sheet_id=99))

    assert _client(session).find_sheet_id("NBA") == 99
    assert session.calls == [METADATA_GET]


def test_find_sheet_id_supports_partial_match() -> None:
    session = FakeSession(sheet_metadata(sheet_id=101, title="NBA Main"))

    assert _client(session).find_sheet_id("NBA", partial=True) == 101


def test_get_sheet_gids_maps_titles_to_ids_and_skips_malformed_entries() -> None:
    session = FakeSession(
        {
            "sheets": [
                {"properties": {"title": "NBA", "sheetId": 10}},
                {"properties": {"title": 123, "sheetId": "bad"}},
                {"properties": {"title": "NFL", "sheetId": 0}},
            ]
        }
    )

    assert _client(session).get_sheet_gids() == {"NBA": 10, "NFL": 0}
    assert session.calls == [METADATA_GET]


def test_get_first_sheet_name_returns_the_first_title() -> None:
    session = FakeSession(
        {"sheets": [{"properties": {"title": "SheetOne"}}, {"properties": {"title": "Two"}}]}
    )

    assert _client(session).get_first_sheet_name() == "SheetOne"
    assert session.calls == [METADATA_GET]


def test_sheet_lookups_share_one_metadata_fetch() -> None:
    session = FakeSession()
    client = _client(session)

    client.get_first_sheet_name()
    client.get_sheet_gids()
    client.find_sheet_id("NBA")
    client.write_values([["x"]], "NBA!A1")

    assert session.metadata_calls() == [METADATA_GET]


# --- sessions ---------------------------------------------------------------


def test_client_without_session_or_provider_raises_on_first_request() -> None:
    client = sheets.SheetClient(spreadsheet_id="abc")

    with pytest.raises(RuntimeError, match="session or credentials provider"):
        client.get_values("A1")


def test_credentials_provider_is_called_once_on_first_request() -> None:
    session = FakeSession()
    built: list[FakeSession] = []

    def provider() -> FakeSession:
        built.append(session)
        return session

    client = sheets.SheetClient(spreadsheet_id="abc", credentials_provider=provider)
    assert built == []

    client.get_values("A1")
    client.clear_range("A1")

    assert built == [session]
    assert len(session.calls) == 2


def test_service_account_provider_requires_credentials(tmp_path) -> None:
    provider = sheets.service_account_provider(str(tmp_path / "missing.json"))

    with pytest.raises(FileNotFoundError, match="client secret"):
        provider()


def test_service_account_provider_returns_an_authorized_session(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = tmp_path / "client_secret.json"
    secret.write_text("{}")
    credentials = object()
    loaded: list[tuple[Any, list[str]]] = []

    def fake_from_file(path, scopes):
        loaded.append((path, scopes))
        return credentials

    monkeypatch.setattr(
        sheets.service_account.Credentials, "from_service_account_file", fake_from_file
    )
    provider = sheets.service_account_provider(str(secret), scopes=["scope-a"])
    assert loaded == []

    session = provider()

    assert isinstance(session, AuthorizedSession)
    assert session.credentials is credentials
    assert loaded == [(secret, ["scope-a"])]


# --- column expansion and stored sheet properties ---------------------------


def test_write_values_expands_sheet_columns_when_range_exceeds_grid() -> None:
    session = FakeSession(sheet_metadata(title="PGAWeekend", column_count=25))

    _client(session).write_values([["x"]], "PGAWeekend!AA4:AM11")

    assert [(call.method, call.url) for call in session.calls] == [
        ("GET", BASE),
        ("POST", f"{BASE}:batchUpdate"),
        ("PUT", f"{BASE}/values/PGAWeekend%21AA4%3AAM11"),
    ]
    assert session.calls[1].json == {
        "requests": [
            {
                "updateSheetProperties": {
                    "properties": {"sheetId": 7, "gridProperties": {"columnCount": 39}},
                    "fields": "gridProperties.columnCount",
                }
            }
        ]
    }


def test_write_values_skips_expand_when_grid_is_large_enough() -> None:
    session = FakeSession(sheet_metadata(title="PGAWeekend", column_count=60))

    _client(session).write_values([["x"]], "PGAWeekend!AA4:AM11")

    assert session.resizes() == []


def test_client_fetches_masked_sheet_properties_once_across_writes() -> None:
    session = FakeSession()
    client = _client(session)

    client.write_values([["x"]], "NBA!A1")
    client.write_values([["y"]], "NBA!B1:C1")
    client.write_values_with_format([["1"]], "NBA!A2:A2", [("A2", NumberFormat.CURRENCY)])
    client.clear_range("NBA!A1")
    assert client.get_values("NBA!A1") == [["v"]]
    assert client.find_sheet_id("NBA") == 7

    assert session.metadata_calls() == [METADATA_GET]


def test_read_only_client_makes_no_metadata_request() -> None:
    session = FakeSession()
    client = _client(session)

    client.get_values("NBA!A1:B2")
    client.clear_range("NBA!C1")

    assert session.metadata_calls() == []


def test_second_write_needing_the_same_width_does_not_resize_again() -> None:
    session = FakeSession(sheet_metadata(column_count=25))
    client = _client(session)

    client.write_values([["x"]], "NBA!AA4:AM11")
    client.write_values([["y"]], "NBA!AB1:AM2")
    client.write_values_with_format([["1"]], "NBA!AM1:AM1", [])

    assert [resize["properties"] for resize in session.resizes()] == [
        {"sheetId": 7, "gridProperties": {"columnCount": 39}}
    ]
    assert len(session.metadata_calls()) == 1


def test_find_sheet_id_refetches_once_for_a_sheet_added_later() -> None:
    added_later = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 7}},
            {"properties": {"title": "NBA Live", "sheetId": 12}},
        ]
    }
    session = FakeSession(sheet_metadata(), added_later)
    client = _client(session)

    assert client.find_sheet_id("NBA") == 7
    assert client.find_sheet_id("Live", partial=True) == 12
    assert client.find_sheet_id("NBA Live") == 12

    assert session.metadata_calls() == [METADATA_GET] * 2


def test_find_sheet_id_returns_none_after_a_single_refetch() -> None:
    session = FakeSession()
    client = _client(session)
    client.find_sheet_id("NBA")

    assert client.find_sheet_id("NFL") is None
    assert len(session.metadata_calls()) == 2


def test_find_sheet_id_does_not_refetch_a_copy_it_just_fetched() -> None:
    session = FakeSession()

    assert _client(session).find_sheet_id("NFL") is None
    assert len(session.metadata_calls()) == 1


def test_write_values_with_format_finds_a_sheet_added_after_first_read() -> None:
    added_later = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 7}},
            {"properties": {"title": "NFL", "sheetId": 8}},
        ]
    }
    session = FakeSession(sheet_metadata(), added_later)
    client = _client(session)
    client.find_sheet_id("NBA")

    client.write_values_with_format([["x"]], "NFL!A1:A1", [])

    assert session.batch_requests()[-1]["updateCells"]["range"]["sheetId"] == 8


def test_write_values_widens_a_sheet_added_after_first_read() -> None:
    added_later = {
        "sheets": [
            {"properties": {"title": "NBA", "sheetId": 7}},
            {"properties": {"title": "NFL", "sheetId": 8, "gridProperties": {"columnCount": 26}}},
        ]
    }
    session = FakeSession(sheet_metadata(), added_later)
    client = _client(session)
    client.find_sheet_id("NBA")

    client.write_values([["x"]], "NFL!A1:AD1")

    assert [resize["properties"] for resize in session.resizes()] == [
        {"sheetId": 8, "gridProperties": {"columnCount": 30}}
    ]
    assert len(session.metadata_calls()) == 2


# --- write_values_with_format -----------------------------------------------


def test_number_format_pinned_patterns() -> None:
    assert NumberFormat.CURRENCY.pattern == "$#,##0"
    assert NumberFormat.PERCENT.pattern == "0.00%"
    assert NumberFormat.DECIMAL(1).pattern == "0.0"
    assert NumberFormat.DECIMAL(0).pattern == "0"


def _format_batch_requests(values, cell_range, formats) -> list[dict]:
    """Drive write_values_with_format and return the requests from its single batchUpdate."""
    session = FakeSession()
    _client(session).write_values_with_format(values, cell_range, formats)

    batch_calls = [call for call in session.calls if call.url == f"{BASE}:batchUpdate"]
    assert len(batch_calls) == 1
    assert batch_calls[0].method == "POST"
    return batch_calls[0].json["requests"]


def test_write_values_with_format_reads_sheet_metadata_once_for_multiple_formats() -> None:
    session = FakeSession()
    _client(session).write_values_with_format(
        [["Alice", 100, 0.5]],
        "NBA!A2:C2",
        [("NBA!B2", NumberFormat.CURRENCY), ("C2", NumberFormat.PERCENT)],
    )

    assert session.metadata_calls() == [METADATA_GET]


def test_write_values_with_format_rejects_cross_sheet_format_range() -> None:
    session = FakeSession(
        {
            "sheets": [
                {"properties": {"title": "NBA", "sheetId": 7}},
                {"properties": {"title": "NFL", "sheetId": 8}},
            ]
        }
    )

    with pytest.raises(ValueError, match="same sheet"):
        _client(session).write_values_with_format(
            [["Alice"]], "NBA!A2:A2", [("NFL!A2", NumberFormat.CURRENCY)]
        )


def test_write_values_with_format_sends_single_batch_update() -> None:
    # One batchUpdate call (one API round trip), but two requests within it:
    # values are written with a fields mask that never mentions format, and
    # the format is applied to just the target cell via a separate repeatCell
    # request — so cells outside `formats` never have their format touched.
    requests = _format_batch_requests(
        [["Alice", 100]], "NBA!A2:B2", [("B2", NumberFormat.CURRENCY)]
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
    requests = _format_batch_requests(
        [["Alice", 100]], "NBA!A2:B2", [("B2", NumberFormat.CURRENCY)]
    )

    name_cell, salary_cell = requests[0]["updateCells"]["rows"][0]["values"]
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
    requests = _format_batch_requests([["", 1, 2.5, "x"]], "NBA!A1:D1", [])

    assert requests[0]["updateCells"]["rows"][0]["values"] == [
        {"userEnteredValue": {"stringValue": ""}},
        {"userEnteredValue": {"numberValue": 1}},
        {"userEnteredValue": {"numberValue": 2.5}},
        {"userEnteredValue": {"stringValue": "x"}},
    ]


def test_write_values_with_format_fields_omit_number_format_when_no_formats() -> None:
    requests = _format_batch_requests([["x"]], "NBA!A1:A1", [])

    assert requests == [
        {
            "updateCells": {
                "range": {
                    "sheetId": 7,
                    "startRowIndex": 0,
                    "endRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": 1,
                },
                "rows": [{"values": [{"userEnteredValue": {"stringValue": "x"}}]}],
                "fields": "userEnteredValue",
            }
        }
    ]


def test_write_values_with_format_raises_when_sheet_not_found() -> None:
    session = FakeSession({"sheets": []})

    with pytest.raises(ValueError, match="could not resolve sheetId"):
        _client(session).write_values_with_format([["x"]], "NBA!A1:A1", [])


def test_write_values_with_format_raises_when_format_range_outside_values() -> None:
    session = FakeSession()

    with pytest.raises(ValueError, match="must be within"):
        _client(session).write_values_with_format(
            [["Alice"]], "NBA!A1:A1", [("B1", NumberFormat.CURRENCY)]
        )


def test_write_values_with_format_rejects_non_user_entered_input_option() -> None:
    session = FakeSession()

    # Simulates a caller that bypasses the Literal type (e.g. a dynamically
    # loaded value); the runtime guard still has to catch it.
    untyped_option = cast(Any, "RAW")
    with pytest.raises(NotImplementedError):
        _client(session).write_values_with_format(
            [["x"]], "NBA!A1:A1", [], value_input_option=untyped_option
        )
    assert session.calls == []
