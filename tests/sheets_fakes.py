"""A fake HTTP session for driving `SheetClient` without Google.

`FakeSession` stands in for google-auth's `AuthorizedSession`: it records each
request's method, URL, query parameters and JSON body, and answers with canned
JSON. Queued responses (or exceptions) are returned first, in order; after
that, each Sheets endpoint gets a plausible default answer.
"""

import json as jsonlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

BASE = "https://sheets.googleapis.com/v4/spreadsheets/abc"
SHEET_PROPERTIES_MASK = "sheets.properties(sheetId,title,gridProperties(rowCount,columnCount))"


def sheet_metadata(sheet_id: int = 7, title: str = "NBA", column_count: int = 60) -> dict:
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


class FakeResponse:
    def __init__(self, status_code: int = 200, payload: Any = None, *, body: bytes | None = None):
        self.status_code = status_code
        if body is None:
            body = b"" if payload is None else jsonlib.dumps(payload).encode()
        self.content = body

    def json(self) -> Any:
        return jsonlib.loads(self.content)


def error_response(status_code: int, message: str, reason: str = "badRequest") -> FakeResponse:
    return FakeResponse(
        status_code,
        {
            "error": {
                "code": status_code,
                "message": message,
                "errors": [{"message": message, "domain": "global", "reason": reason}],
            }
        },
    )


@dataclass(frozen=True)
class Call:
    method: str
    url: str
    params: dict[str, Any] | None
    json: Any


class FakeSession:
    """Records requests; answers from `queue`, then from per-endpoint defaults.

    `metadata` lists the payloads returned by successive spreadsheet-metadata
    GETs; the last one repeats once the list is exhausted.
    """

    def __init__(self, *metadata: dict, queue: Sequence[FakeResponse | Exception] = ()):
        self.metadata = list(metadata) or [sheet_metadata()]
        self.queue: list[FakeResponse | Exception] = list(queue)
        self.calls: list[Call] = []
        self.timeouts: list[float | None] = []

    def request(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
        json: Any = None,
        timeout: float | None = None,
    ) -> FakeResponse:
        self.calls.append(Call(method, url, params, json))
        self.timeouts.append(timeout)
        if self.queue:
            item = self.queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return FakeResponse(200, self._default(method, url))

    def _default(self, method: str, url: str) -> dict:
        if method == "GET" and url == BASE:
            index = min(len(self.metadata_calls()), len(self.metadata)) - 1
            return self.metadata[index]
        if "/values/" in url and method == "GET":
            return {"values": [["v"]]}
        if url.endswith(":clear"):
            return {"clearedRange": "NBA!A1"}
        if method == "PUT":
            return {"updatedCells": 1}
        return {}

    def metadata_calls(self) -> list[Call]:
        return [call for call in self.calls if call.method == "GET" and call.url == BASE]

    def batch_requests(self) -> list[dict]:
        return [
            request
            for call in self.calls
            if call.url == f"{BASE}:batchUpdate"
            for request in call.json["requests"]
        ]

    def resizes(self) -> list[dict]:
        return [
            r["updateSheetProperties"]
            for r in self.batch_requests()
            if "updateSheetProperties" in r
        ]
