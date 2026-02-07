import logging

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
