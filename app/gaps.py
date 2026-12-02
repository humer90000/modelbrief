"""What the desk can see is missing, and the one click that puts it there."""

from app.catalog import JOBS
from app.db import ApiKey, Channel, Rule, Source, Tool, get_setting, put_setting
from app.make import _ensure_channel, create_job
from app.work import model_in_use

OFFER_IDS = ("chat", "voice", "papers", "service", "sales", "agent")
_VOICE = {"speechresult", "transcriptiontext"}
_CHAT_PRESETS = {"site", "telegram", "whatsapp"}

# one stock line is enough to know the job was put here
_MARK = {
    "papers": "answer only from the notes. if the notes do not say it, say so and hand off.",
    "service": "if they ask where an order is and there is no order number, ask for it.",
    "sales": "the listed price is the price. do not offer a discount that is not written.",
    "agent": "a tool is only one saved on this desk. do not call any other address.",
    "voice": "calls are taken 9 to 17 on weekdays.",
}


def list_gaps(db) -> dict:
    channels = db.query(Channel).all()
    rules = {(row.body or "").strip().lower() for row in db.query(Rule).all()}
    sources = db.query(Source).count()
    tools = db.query(Tool).filter(Tool.enabled == True).count()
    keys = db.query(ApiKey).count()
    dismissed = _dismissed(db)
    voice = [row for row in channels if _is_voice(row)]
    chat = [row for row in channels if _is_chat(row)]
    notes = []
    offers = []

    # a missing model or a dead mailbox is a note. it does not block the desk
    if model_in_use(db) is None:
        notes.append(_row(
            "model",
            "Model",
            "You can connect one. Checks and replies use it when it is there.",
            "Open models",
            "goto",
            goto="models",
        ))
    for row in channels:
        if row.kind != "email" or not row.enabled:
            continue
        err = (row.last_error or "").strip()
        if not err:
            continue
        secret = str((row.config or {}).get("password") or "")
        if secret:
            err = err.replace(secret, "••••")
        notes.append(_row(
            f"mail-{row.id}",
            row.name,
            err[:180],
            "Open channels",
            "goto",
            goto="channels",
        ))
        break

    # offers are optional. a saved hook counts even when it is turned off
    if not chat and keys == 0:
        offers.append(_row(
            "chat",
            "Chatbot",
            "A site, Telegram, or WhatsApp hook, if you want messages to land here.",
            "Set up",
            "choose",
            choices=[
                {"id": "site", "label": "Site chat"},
                {"id": "telegram", "label": "Telegram"},
                {"id": "whatsapp", "label": "WhatsApp"},
            ],
        ))
    if not voice:
        offers.append(_row(
            "voice",
            "Voice assistant",
            "A phone hook for a question or a booking, if you want one.",
            "Set up",
            "create",
        ))
    if sources == 0:
        if _has(rules, "papers"):
            offers.append(_row(
                "papers",
                "Document desk",
                "You can drop a file. Answers can use it when it is there.",
                "Drop a file",
                "goto",
                goto="sources",
            ))
        else:
            offers.append(_row(
                "papers",
                "Document desk",
                "A policy or a guide, if you want answers from a file.",
                "Set up",
                "create",
            ))
    if not _has(rules, "service"):
        offers.append(_row(
            "service",
            "Customer service",
            "Lines for complaints and order questions, if you want them.",
            "Set up",
            "create",
        ))
    if not _has(rules, "sales"):
        offers.append(_row(
            "sales",
            "Sales desk",
            "Lines for price and payment, if you want them.",
            "Set up",
            "create",
        ))
    if tools == 0 and _has(rules, "agent"):
        offers.append(_row(
            "agent",
            "Workflow agent",
            "You can add an API or an n8n webhook. The desk calls it only if you do.",
            "Add the URL",
            "goto",
            goto="tools",
        ))
    elif not _has(rules, "agent"):
        missing = "An API or an n8n webhook, if you want the desk to call one."
        if tools:
            missing = "Rules for when to call the address you saved, if you want them."
        offers.append(_row("agent", "Workflow agent", missing, "Set up", "create"))

    hidden = [item["id"] for item in offers if item["id"] in dismissed]
    offers = [item for item in offers if item["id"] not in dismissed]
    return {"blockers": [], "offers": offers, "hidden": hidden, "notes": notes}


def apply_gap(db, gap_id: str, choice: str = "") -> dict:
    if gap_id == "chat":
        preset = (choice or "site").strip().lower()
        if preset not in _CHAT_PRESETS:
            raise ValueError("pick site, telegram, or whatsapp")
        channel_id, created = _ensure_channel(db, preset)
        return {
            "id": "chat",
            "title": "Chatbot",
            "added_rules": 0,
            "added_cases": 0,
            "channel_id": channel_id,
            "channel_created": created,
            "needs_tool": False,
            "needs_file": False,
            "needs_lines": db.query(Rule).count() == 0,
        }
    job_id = gap_id if gap_id in {"voice", "papers", "service", "sales", "agent"} else ""
    if not job_id or not any(item["id"] == job_id for item in JOBS):
        raise KeyError(gap_id)
    loaded = create_job(db, job_id)
    return {
        **loaded,
        "needs_file": job_id == "papers" and db.query(Source).count() == 0,
        "needs_lines": False,
    }


def hide_gap(db, gap_id: str):
    if gap_id not in OFFER_IDS:
        raise KeyError(gap_id)
    cur = _dismissed(db)
    cur.add(gap_id)
    _store(db, cur)


def show_gap(db, gap_id: str):
    if gap_id != "all" and gap_id not in OFFER_IDS:
        raise KeyError(gap_id)
    cur = set() if gap_id == "all" else _dismissed(db) - {gap_id}
    _store(db, cur)


def _store(db, ids: set[str]):
    put_setting(db, "gaps_off", ",".join(sorted(ids)))
    db.commit()


def _dismissed(db) -> set[str]:
    raw = get_setting(db, "gaps_off") or ""
    return {part.strip() for part in raw.split(",") if part.strip() in OFFER_IDS}


def _has(rules: set[str], job_id: str) -> bool:
    return _MARK[job_id] in rules


def _is_voice(row: Channel) -> bool:
    path = (row.text_path or "").lower()
    alt = str((row.config or {}).get("alt_path") or "").lower()
    return path in _VOICE or alt in _VOICE


def _is_chat(row: Channel) -> bool:
    if row.kind == "email" or _is_voice(row):
        return False
    return row.kind in {"webhook", "telegram"}


def _row(gid, title, missing, button, kind, goto="", channel_id=None, choices=None) -> dict:
    out = {
        "id": gid,
        "title": title,
        "missing": missing,
        "button": button,
        "kind": kind,
        "goto": goto,
        "channel_id": channel_id,
    }
    if choices:
        out["choices"] = choices
    return out
