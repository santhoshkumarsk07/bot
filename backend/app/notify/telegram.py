"""Notifications + Telegram alerts.

Every alert is recorded as a Notification row (so the app shows the feed), and
also sent to Telegram when TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID are configured.
Without credentials the alert is marked `simulated` and only recorded — nothing
is sent. Inline buttons (e.g. the re-login button) are passed to Telegram's
inline keyboard when live.

Uses urllib from the standard library (no extra dependency). Best-effort with a
short timeout; a Telegram failure never breaks the caller.
"""
from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Notification

log = logging.getLogger("algodesk.notify")


def _send_telegram(text: str, buttons: list[dict] | None) -> bool:
    settings = get_settings()
    token = settings.telegram_bot_token
    chat_id = settings.telegram_chat_id
    if not token or not chat_id:
        return False
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if buttons:
        payload["reply_markup"] = json.dumps({"inline_keyboard": [buttons]})
    try:
        data = urllib.parse.urlencode(payload).encode()
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage", data=data
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except Exception as e:  # pragma: no cover - network dependent
        log.warning("telegram send failed: %s", e)
        return False


def notify(
    db: Session,
    *,
    owner_id: int | None,
    category: str,
    level: str,
    title: str,
    body: str = "",
    data: dict | None = None,
    buttons: list[dict] | None = None,
) -> Notification:
    """Record a notification and send it to Telegram when configured."""
    text = f"<b>{title}</b>\n{body}" if body else f"<b>{title}</b>"
    delivered = _send_telegram(text, buttons)
    n = Notification(
        owner_id=owner_id, category=category, level=level, title=title, body=body,
        data=data or {}, delivered=delivered, simulated=not delivered,
    )
    db.add(n)
    db.commit()
    db.refresh(n)
    return n


def relogin_button() -> list[dict]:
    """Inline keyboard with a re-login prompt (per spec)."""
    return [{"text": "🔑 Re-login to Dhan", "callback_data": "dhan_relogin"}]
