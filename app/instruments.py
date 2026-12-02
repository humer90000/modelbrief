"""What the owner already runs. Teaching writes drafts. It does not connect anything."""

from app.catalog import JOBS, load_job
from app.db import FilterRow

# job is the pack of lines. later is a sentence for after they publish, if they want live messages.
INSTRUMENTS = [
    {
        "id": "site",
        "title": "Your website",
        "have": "A page or a form that already receives people.",
        "job": "service",
        "later": "The site calls /v1/handle when you want those messages to pass through.",
    },
    {
        "id": "whatsapp",
        "title": "WhatsApp",
        "have": "The business chat you already answer.",
        "job": "service",
        "later": "Paste the hook into the WhatsApp app you already use.",
    },
    {
        "id": "telegram",
        "title": "Telegram",
        "have": "A bot you already run.",
        "job": "service",
        "later": "The bot token goes on the Telegram channel, after you publish.",
    },
    {
        "id": "instagram",
        "title": "Instagram",
        "have": "DMs you already get.",
        "job": "service",
        "later": "The hook goes on the Instagram app you already have.",
    },
    {
        "id": "facebook",
        "title": "Facebook",
        "have": "Messenger on a page you already run.",
        "job": "service",
        "later": "The hook goes on the page you already have.",
    },
    {
        "id": "phone",
        "title": "The phone",
        "have": "Calls you already take. The words arrive as text.",
        "job": "voice",
        "later": "Point the phone service at the hook when you want live calls to pass through.",
    },
    {
        "id": "assistant",
        "title": "Voice assistant",
        "have": "A spoken assistant you already run. It sends the words and speaks the reply.",
        "job": "assistant",
        "later": "That service calls /v1/handle. This desk does not place the call.",
    },
    {
        "id": "mail",
        "title": "Email",
        "have": "An inbox you already read.",
        "job": "inbox",
        "later": "The mailbox can be polled after you publish. This desk still does not send mail.",
    },
    {
        "id": "shop",
        "title": "The shop",
        "have": "A store that already takes orders.",
        "job": "shop",
        "later": "The shop's backend calls /v1/handle.",
    },
    {
        "id": "delivery",
        "title": "Delivery",
        "have": "A delivery run you already do.",
        "job": "delivery",
        "later": "The dispatch program calls /v1/handle when someone asks where it is.",
    },
    {
        "id": "classes",
        "title": "Classes",
        "have": "A studio, a gym, or a class list you already keep.",
        "job": "studio",
        "later": "The booking page calls /v1/handle. This desk does not take the payment.",
    },
    {
        "id": "cafe",
        "title": "The cafe",
        "have": "A cafe or a kitchen that already answers the phone and messages.",
        "job": "food",
        "later": "Those messages can pass through later. Nothing is connected now.",
    },
    {
        "id": "trade",
        "title": "Call-out",
        "have": "You already drive to the job.",
        "job": "trade",
        "later": "The form or the message app calls /v1/handle when you want live jobs to pass through.",
    },
    {
        "id": "booking",
        "title": "Booking",
        "have": "A page or a program that already takes appointments.",
        "job": "desk",
        "later": "That program calls /v1/handle, or you save its address under Tools.",
    },
    {
        "id": "reviews",
        "title": "Reviews",
        "have": "Reviews that already show up on Google, Facebook, or the shop.",
        "job": "reviews",
        "later": "Paste a review in. The review site is not connected.",
    },
    {
        "id": "papers",
        "title": "Your files",
        "have": "Policies and guides you already keep.",
        "job": "papers",
        "later": "Whoever asks calls /v1/handle. Drop the files under Sources.",
    },
    {
        "id": "program",
        "title": "Your program",
        "have": "Software or n8n you already run.",
        "job": "agent",
        "later": "It can call this desk, or this desk can call an address you save under Tools.",
    },
]


def list_instruments() -> list[dict]:
    rows = []
    for item in INSTRUMENTS:
        job = _job(item["job"])
        rows.append(
            {
                "id": item["id"],
                "title": item["title"],
                "have": item["have"],
                "job": item["job"],
                "pack": job["title"],
                "teach": job["teach"],
                "later": item["later"],
            }
        )
    return rows


def teach(db, instrument_id: str, filter_id: int | None = None) -> dict:
    item = next((row for row in INSTRUMENTS if row["id"] == instrument_id), None)
    if item is None:
        raise KeyError(instrument_id)
    loaded = load_job(db, item["job"], filter_id=filter_id)
    _remember(db, filter_id, item["id"])
    return {
        **loaded,
        "instrument": item["title"],
        "later": item["later"],
    }


def _remember(db, filter_id: int | None, instrument_id: str) -> None:
    if not filter_id:
        return
    row = db.get(FilterRow, filter_id)
    if row is None or (row.instrument or "").strip():
        return
    row.instrument = instrument_id
    db.commit()


def _job(job_id: str) -> dict:
    job = next((row for row in JOBS if row["id"] == job_id), None)
    if job is None:
        raise KeyError(job_id)
    return job
