"""Send the reply back. Only when the owner asked for that channel."""

import smtplib
from email.message import EmailMessage
from urllib.parse import urlparse

import httpx

from app.score import dig


def wants_send(config: dict | None, kind: str) -> bool:
    flag = (config or {}).get("send")
    if flag is None or flag == "":
        # a telegram token was already the ask. the other messengers stay quiet.
        return kind == "telegram"
    return str(flag).strip().lower() in {"1", "true", "yes", "on"}


def send_back(kind: str, config: dict | None, payload: dict, text: str) -> str:
    cfg = config or {}
    reply_kind = str(cfg.get("reply_kind") or kind or "")
    if not (text or "").strip() or not wants_send(cfg, reply_kind):
        return ""
    try:
        if reply_kind == "telegram":
            return _telegram(cfg, payload, text)
        if reply_kind == "whatsapp":
            return _whatsapp(cfg, payload, text)
        if reply_kind in {"instagram", "facebook"}:
            return _messenger(cfg, payload, text)
        if reply_kind == "slack":
            return _slack(cfg, payload, text)
        if reply_kind in {"sms", "voice"}:
            return _sms(cfg, payload, text)
        if reply_kind == "email" or kind == "email":
            return ""
    except Exception as exc:
        return str(exc)[:200]
    return ""


def send_mail(config: dict | None, to: str, text: str) -> str:
    cfg = config or {}
    if not wants_send(cfg, "email"):
        return ""
    to = (to or "").strip()
    if not to or not (text or "").strip():
        return ""
    host = (cfg.get("smtp_host") or "").strip()
    if not host:
        return "smtp host is missing"
    port = int(cfg.get("smtp_port") or 587)
    sender = (cfg.get("mail_from") or cfg.get("user") or "").strip()
    if not sender:
        return "mail from is missing"
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = (cfg.get("subject") or "Re")[:180]
    msg.set_content(text[:8000])
    try:
        with smtplib.SMTP(host, port, timeout=12) as smtp:
            user = (cfg.get("smtp_user") or "").strip()
            password = cfg.get("smtp_password") or cfg.get("password") or ""
            if user:
                smtp.login(user, password)
            smtp.send_message(msg)
    except Exception as exc:
        return str(exc)[:200]
    return ""


def _base(cfg: dict, usual: str) -> str:
    raw = (cfg.get("api_base") or usual).rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("api address should start with http")
    return raw


def _telegram(cfg: dict, payload: dict, text: str) -> str:
    token = cfg.get("bot_token") or ""
    chat_id = dig(payload, "message.chat.id")
    if not token or not chat_id:
        return ""
    base = _base(cfg, "https://api.telegram.org")
    res = httpx.post(
        f"{base}/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text[:4000]},
        timeout=20,
    )
    if res.status_code >= 400:
        return res.text[:200]
    return ""


def _whatsapp(cfg: dict, payload: dict, text: str) -> str:
    token = cfg.get("token") or ""
    phone_id = cfg.get("sender") or ""
    to = dig(payload, "entry.0.changes.0.value.messages.0.from") or dig(payload, "From")
    if not token or not phone_id or not to:
        return "whatsapp needs a token, a phone id, and the sender"
    base = _base(cfg, "https://graph.facebook.com/v21.0")
    res = httpx.post(
        f"{base}/{phone_id}/messages",
        headers={"Authorization": f"Bearer {token}"},
        json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text[:4000]}},
        timeout=20,
    )
    if res.status_code >= 400:
        return res.text[:200]
    return ""


def _messenger(cfg: dict, payload: dict, text: str) -> str:
    token = cfg.get("token") or ""
    page = cfg.get("sender") or ""
    who = dig(payload, "entry.0.messaging.0.sender.id")
    if not token or not page or not who:
        return "messenger needs a token, a page id, and the sender"
    base = _base(cfg, "https://graph.facebook.com/v21.0")
    res = httpx.post(
        f"{base}/{page}/messages",
        headers={"Authorization": f"Bearer {token}"},
        json={"recipient": {"id": who}, "message": {"text": text[:2000]}},
        timeout=20,
    )
    if res.status_code >= 400:
        return res.text[:200]
    return ""


def _slack(cfg: dict, payload: dict, text: str) -> str:
    token = cfg.get("token") or ""
    channel = dig(payload, "event.channel") or cfg.get("sender") or ""
    if not token or not channel:
        return "slack needs a token and a channel"
    base = _base(cfg, "https://slack.com/api/chat.postMessage")
    res = httpx.post(
        base,
        headers={"Authorization": f"Bearer {token}"},
        json={"channel": channel, "text": text[:4000]},
        timeout=20,
    )
    if res.status_code >= 400:
        return res.text[:200]
    return ""


def _sms(cfg: dict, payload: dict, text: str) -> str:
    sid = cfg.get("sender") or ""
    token = cfg.get("token") or ""
    origin = cfg.get("mail_from") or cfg.get("from") or ""
    to = dig(payload, "From") or dig(payload, "from") or ""
    if not sid or not token or not origin or not to:
        return "sms needs an account, a token, a from number, and the caller"
    base = _base(cfg, "https://api.twilio.com")
    res = httpx.post(
        f"{base}/2010-04-01/Accounts/{sid}/Messages.json",
        auth=(sid, token),
        data={"From": origin, "To": to, "Body": text[:1400]},
        timeout=20,
    )
    if res.status_code >= 400:
        return res.text[:200]
    return ""
