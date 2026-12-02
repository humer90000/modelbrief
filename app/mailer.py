import email
import imaplib
from datetime import datetime, timezone

from app.db import SeenMail
from app.work import do_handle

# TODO: gmail wants an app password. oauth can wait until someone actually asks.


def poll_due(db):
    from app.db import Channel

    now = datetime.now(timezone.utc)
    rows = db.query(Channel).filter(Channel.kind == "email", Channel.enabled == True).all()
    for channel in rows:
        if channel.last_poll is not None:
            last = channel.last_poll
            # sqlite hands this back without a timezone
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            age = (now - last).total_seconds()
            every = int((channel.config or {}).get("every") or 120)
            if age < every:
                continue
        try:
            _pull(db, channel)
            channel.last_error = ""
        except Exception as exc:
            channel.last_error = str(exc)[:240]
        channel.last_poll = datetime.now(timezone.utc)
        db.commit()


def _pull(db, channel):
    cfg = channel.config or {}
    host = cfg.get("host") or ""
    user = cfg.get("user") or ""
    password = cfg.get("password") or ""
    if not host or not user:
        raise RuntimeError("mailbox host and user are required")
    port = int(cfg.get("port") or 993)
    # drop the sqlite read before the socket. a dead host used to stall saves.
    db.commit()
    box = imaplib.IMAP4_SSL(host, port, timeout=12)
    try:
        box.login(user, password)
        box.select(cfg.get("folder") or "INBOX")
        typ, data = box.search(None, "UNSEEN")
        if typ != "OK":
            return
        ids = (data[0] or b"").split()
        for uid in ids[:15]:
            key = uid.decode("ascii", "ignore")
            seen = (
                db.query(SeenMail)
                .filter(SeenMail.channel_id == channel.id, SeenMail.uid == key)
                .first()
            )
            if seen:
                continue
            # the unread check is a read. don't hold it across the fetch.
            db.commit()
            typ, fetched = box.fetch(uid, "(RFC822)")
            if typ != "OK" or not fetched or not isinstance(fetched[0], tuple):
                continue
            raw = fetched[0][1]
            text = _mail_text(raw)
            if text.strip():
                result = do_handle(db, text, source=f"email:{channel.name}")
                db.commit()
                err = _post_reply(channel, result, _from_addr(raw))
                if err:
                    channel.last_error = err
            db.add(SeenMail(channel_id=channel.id, uid=key))
            db.commit()
            box.store(uid, "+FLAGS", "\\Seen")
    finally:
        try:
            box.logout()
        except Exception:
            pass


def _mail_text(raw: bytes) -> str:
    msg = email.message_from_bytes(raw)
    bits = []
    if msg.get("from"):
        bits.append("From: " + msg.get("from"))
    if msg.get("subject"):
        bits.append("Subject: " + msg.get("subject"))
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() != "text/plain":
                continue
            payload = part.get_payload(decode=True) or b""
            body = payload.decode(part.get_content_charset() or "utf-8", "replace")
            break
    else:
        payload = msg.get_payload(decode=True) or b""
        body = payload.decode(msg.get_content_charset() or "utf-8", "replace")
    bits.append(body.strip())
    return "\n".join(bits)[:20000]


def _from_addr(raw: bytes) -> str:
    msg = email.message_from_bytes(raw)
    who = email.utils.parseaddr(msg.get("reply-to") or msg.get("from") or "")[1]
    return who


def _post_reply(channel, result: dict, to: str = "") -> str:
    from app.outbox import send_mail

    sent = send_mail(channel.config or {}, to, result.get("text") or "")
    if sent:
        return sent
    if not channel.reply_url or not (result.get("text") or ""):
        return ""
    import httpx

    try:
        httpx.post(
            channel.reply_url,
            json={
                "text": result.get("text") or "",
                "action": result.get("action") or "",
                "version": result.get("version") or 0,
                "channel_id": channel.id,
            },
            timeout=20,
        )
    except Exception as exc:
        return str(exc)[:240]
    return ""
