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
