import logging

import pytest

from dfs_common import discord


def test_webhook_sender_posts(monkeypatch):
    sent = {}

    def fake_post(url, json=None, timeout=None, headers=None):
        sent["url"] = url
        sent["json"] = json
        return type("Resp", (), {"status_code": 204, "text": ""})()

    monkeypatch.setattr(discord.requests, "post", fake_post)
    sender = discord.WebhookSender("http://example")
    sender.send_message("hello")
    assert sent["json"]["content"] == "hello"


class _Resp:
    def __init__(self, status_code=200, headers=None, text="ok"):
        self.status_code = status_code
        self.headers = headers or {}
        self.text = text

    def json(self):
        return {"retry_after": 0.0}


def test_webhook_sender_chunks_and_prefixes(monkeypatch):
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(kwargs.get("json", {}).get("content"))
        return _Resp(status_code=200)

    monkeypatch.setattr(discord.requests, "post", fake_post)

    sender = discord.WebhookSender("http://example", chunk_messages=True)
    sender.send_message("a" * 1901)

    assert calls == ["(part 1/2)\n" + ("a" * 1900), "(part 2/2)\n" + "a"]


def test_webhook_sender_retries_rate_limit(monkeypatch):
    calls = []

    def fake_post(*args, **kwargs):
        calls.append((args, kwargs))
        if len(calls) == 1:
            return _Resp(status_code=429, headers={"Retry-After": "0"})
        return _Resp(status_code=200)

    monkeypatch.setattr(discord.requests, "post", fake_post)
    monkeypatch.setattr(discord.time, "sleep", lambda *_: None)

    sender = discord.WebhookSender("http://example")
    sender.send_message("hello")

    assert len(calls) == 2


def test_webhook_sender_skips_empty_message(monkeypatch, caplog):
    def fake_post(*_args, **_kwargs):
        raise AssertionError("Unexpected request")

    monkeypatch.setattr(discord.requests, "post", fake_post)

    logger = logging.getLogger("dfs_common.tests.discord")
    sender = discord.WebhookSender("http://example", logger=logger)
    with caplog.at_level(logging.WARNING):
        sender.send_message("")

    assert "empty message" in caplog.text.lower()


def test_webhook_sender_raises_on_network_error(monkeypatch):
    def fake_post(*_args, **_kwargs):
        raise discord.RequestException("boom")

    monkeypatch.setattr(discord.requests, "post", fake_post)

    sender = discord.WebhookSender("http://example")
    with pytest.raises(discord.WebhookSendError, match="boom"):
        sender.send_message("hello")


@pytest.mark.parametrize("status", [400, 404, 500, 503])
def test_webhook_sender_raises_on_error_status(monkeypatch, status):
    monkeypatch.setattr(
        discord.requests, "post", lambda *_a, **_k: _Resp(status_code=status, text="nope")
    )

    sender = discord.WebhookSender("http://example")
    with pytest.raises(discord.WebhookSendError, match=f"status={status}"):
        sender.send_message("hello")


def test_webhook_sender_raises_when_rate_limit_retry_fails(monkeypatch):
    responses = iter([_Resp(status_code=429, headers={"Retry-After": "0"}), _Resp(status_code=500)])
    monkeypatch.setattr(discord.requests, "post", lambda *_a, **_k: next(responses))
    monkeypatch.setattr(discord.time, "sleep", lambda *_: None)

    sender = discord.WebhookSender("http://example")
    with pytest.raises(discord.WebhookSendError, match="status=500"):
        sender.send_message("hello")


def test_webhook_sender_raises_when_rate_limit_retry_hits_network_error(monkeypatch):
    calls = []

    def fake_post(*_a, **_k):
        calls.append(1)
        if len(calls) == 1:
            return _Resp(status_code=429, headers={"Retry-After": "0"})
        raise discord.RequestException("down")

    monkeypatch.setattr(discord.requests, "post", fake_post)
    monkeypatch.setattr(discord.time, "sleep", lambda *_: None)

    sender = discord.WebhookSender("http://example")
    with pytest.raises(discord.WebhookSendError, match="down"):
        sender.send_message("hello")


COMPONENTS = [{"type": 17, "components": [{"type": 10, "content": "hi"}]}]


@pytest.mark.parametrize(
    ("webhook", "expected_url"),
    [
        ("http://example/hook", "http://example/hook?with_components=true&wait=true"),
        (
            "http://example/hook?thread_id=9",
            "http://example/hook?thread_id=9&with_components=true&wait=true",
        ),
    ],
)
def test_send_components_posts_v2_payload(monkeypatch, webhook, expected_url):
    sent = []

    def fake_post(url, json=None, timeout=None):
        sent.append((url, json))
        return _Resp(status_code=204, text="")

    monkeypatch.setattr(discord.requests, "post", fake_post)

    discord.WebhookSender(webhook).send_components(COMPONENTS)

    assert sent == [(expected_url, {"components": COMPONENTS, "flags": 32768})]


def test_send_components_raises_on_network_error(monkeypatch):
    def fake_post(*_a, **_k):
        raise discord.RequestException("boom")

    monkeypatch.setattr(discord.requests, "post", fake_post)

    with pytest.raises(discord.WebhookSendError, match="boom"):
        discord.WebhookSender("http://example").send_components(COMPONENTS)


@pytest.mark.parametrize("status", [400, 404, 500, 503])
def test_send_components_raises_on_error_status(monkeypatch, status):
    monkeypatch.setattr(
        discord.requests, "post", lambda *_a, **_k: _Resp(status_code=status, text="nope")
    )

    with pytest.raises(discord.WebhookSendError, match=f"status={status}"):
        discord.WebhookSender("http://example").send_components(COMPONENTS)


def test_send_components_retries_rate_limit_then_succeeds(monkeypatch):
    urls = []
    responses = iter([_Resp(status_code=429, headers={"Retry-After": "0"}), _Resp(status_code=200)])

    def fake_post(url, **_k):
        urls.append(url)
        return next(responses)

    monkeypatch.setattr(discord.requests, "post", fake_post)
    monkeypatch.setattr(discord.time, "sleep", lambda *_: None)

    discord.WebhookSender("http://example").send_components(COMPONENTS)

    assert urls == ["http://example?with_components=true&wait=true"] * 2


def test_send_components_raises_when_rate_limit_retry_fails(monkeypatch):
    responses = iter([_Resp(status_code=429, headers={"Retry-After": "0"}), _Resp(status_code=500)])
    monkeypatch.setattr(discord.requests, "post", lambda *_a, **_k: next(responses))
    monkeypatch.setattr(discord.time, "sleep", lambda *_: None)

    with pytest.raises(discord.WebhookSendError, match="status=500"):
        discord.WebhookSender("http://example").send_components(COMPONENTS)
