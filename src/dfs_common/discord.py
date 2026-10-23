import logging
import time
from collections.abc import Iterable

import requests
from requests.exceptions import RequestException


class WebhookSendError(Exception):
    """A Discord webhook message was not delivered."""


class WebhookSender:
    def __init__(
        self,
        webhook: str,
        *,
        chunk_messages: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        self.webhook = webhook
        self.chunk_messages = chunk_messages
        self.logger = logger or logging.getLogger(__name__)

    def _chunk_message(self, text: str, limit: int = 1900) -> Iterable[str]:
        if not text:
            yield ""
            return

        parts = text.split("\n\n")
        buf = ""
        for p in parts:
            candidate = p if not buf else (buf + "\n\n" + p)
            if len(candidate) <= limit:
                buf = candidate
            else:
                if buf:
                    yield buf
                    buf = ""
                if len(p) <= limit:
                    yield p
                else:
                    lines = p.splitlines()
                    cur = ""
                    for line in lines:
                        cand = line if not cur else (cur + "\n" + line)
                        if len(cand) <= limit:
                            cur = cand
                        else:
                            if cur:
                                yield cur
                            remaining = line
                            while len(remaining) > limit:
                                yield remaining[:limit]
                                remaining = remaining[limit:]
                            cur = remaining
                    if cur:
                        yield cur
        if buf:
            yield buf

    def send_message(self, message: str) -> None:
        """Send ``message``; raise ``WebhookSendError`` if it was not delivered."""
        logger = self.logger
        chunks = [c for c in self._chunk_message(str(message) or "") if c.strip()]
        if not self.chunk_messages:
            chunks = chunks[:1]

        if not chunks:
            logger.warning("Discord: attempted to send an empty message; skipping.")
            return

        total = len(chunks)
        for idx, chunk in enumerate(chunks, start=1):
            content = chunk if total == 1 else f"(part {idx}/{total})\n{chunk}"
            payload = {"content": content}
            try:
                resp = requests.post(self.webhook, json=payload, timeout=15)
            except RequestException as ex:
                logger.error("Discord webhook network error: %s", ex)
                raise WebhookSendError(f"Discord webhook network error: {ex}") from ex

            if resp.status_code == 429:
                retry_after = 0.5
                try:
                    ra = resp.headers.get("Retry-After") or resp.json().get("retry_after")
                    if ra is not None:
                        retry_after = float(ra)
                except Exception:
                    pass
                logger.warning("Discord rate limited; sleeping for %.2fs", retry_after)
                time.sleep(retry_after)
                try:
                    resp = requests.post(self.webhook, json=payload, timeout=15)
                except RequestException as ex:
                    logger.error("Discord webhook retry failed: %s", ex)
                    raise WebhookSendError(f"Discord webhook retry failed: {ex}") from ex

            if not (200 <= resp.status_code < 300):
                body = getattr(resp, "text", "<no body>")[:500]
                logger.error("Discord webhook post failed (status=%s): %s", resp.status_code, body)
                raise WebhookSendError(
                    f"Discord webhook post failed (status={resp.status_code}): {body}"
                )
            elif total > 1:
                time.sleep(0.35)
