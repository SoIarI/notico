"""Telegram Bot API webhook — receives /start <token> deep-link clicks and
resolves them back to a recipient (Section 7 onboarding: "the one place
merchants will get stuck"). Separate from the Ewity webhook receiver;
Telegram's own auth scheme (a shared secret header, not HMAC) applies here.

One-time setup (not automated — see README): register this URL with
Telegram via `POST https://api.telegram.org/bot<token>/setWebhook` with
`secret_token=<TELEGRAM_WEBHOOK_SECRET>`.
"""

import hmac
import logging

import httpx
from fastapi import APIRouter, Header, HTTPException, Request

from app.config import settings
from app.db.client import get_pool
from app.recipients import repository as recipients_repo

router = APIRouter()
log = logging.getLogger("notico.telegram_webhook")

_http_client = httpx.AsyncClient(base_url=f"https://api.telegram.org/bot{settings.telegram_bot_token}", timeout=10.0)


async def _reply(chat_id: str, text: str) -> None:
    try:
        resp = await _http_client.post("/sendMessage", json={"chat_id": chat_id, "text": text})
        resp.raise_for_status()
    except httpx.HTTPError:
        log.exception("failed to reply to telegram chat=%s", chat_id)


@router.post("/webhooks/telegram")
async def receive_telegram_update(
    request: Request,
    x_telegram_bot_api_secret_token: str = Header(default=""),
):
    if not hmac.compare_digest(x_telegram_bot_api_secret_token, settings.telegram_webhook_secret):
        raise HTTPException(status_code=401, detail="invalid secret token")

    update = await request.json()
    message = update.get("message")
    if message is None or "text" not in message:
        return {"status": "ignored"}  # edited_message, callback_query, etc. — nothing to do

    chat_id = str(message["chat"]["id"])
    text = message["text"].strip()

    if not text.startswith("/start"):
        return {"status": "ignored"}

    token = text.removeprefix("/start").strip()
    if not token:
        await _reply(chat_id, "Hi! To link this chat to a Notico recipient, use the link your Notico admin sent you.")
        return {"status": "ok"}

    pool = await get_pool()
    async with pool.acquire() as conn:
        recipient = await recipients_repo.link_telegram_by_token(conn, token, chat_id)

    if recipient is None:
        await _reply(chat_id, "This link is invalid or has already been used. Ask your Notico admin for a new one.")
    else:
        await _reply(chat_id, f"You're linked, {recipient.name}! You'll now receive Notico alerts in this chat.")

    return {"status": "ok"}
