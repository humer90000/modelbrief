"""Create the pieces a job needs. Drafts first. A channel only when messages arrive that way."""

import secrets

from app.catalog import JOBS, load_job
from app.db import Channel, Tool
from app.presets import PRESETS


def create_job(db, job_id: str) -> dict:
    job = next((item for item in JOBS if item["id"] == job_id), None)
    if job is None:
        raise KeyError(job_id)
    loaded = load_job(db, job_id)
    channel_id = None
    channel_created = False
    preset_id = job.get("preset") or ""
    if preset_id:
        channel_id, channel_created = _ensure_channel(db, preset_id)
    has_tool = db.query(Tool).filter(Tool.enabled == True).count() > 0
    return {
        **loaded,
        "channel_id": channel_id,
        "channel_created": channel_created,
        "needs_tool": bool(job.get("wants_tool")) and not has_tool,
    }


def _ensure_channel(db, preset_id: str) -> tuple[int | None, bool]:
    preset = next((item for item in PRESETS if item["id"] == preset_id), None)
    if preset is None:
        return None, False
    for row in db.query(Channel).all():
        if row.kind == preset["kind"] and row.text_path == preset["path"] and row.name == preset["label"]:
            return row.id, False
    cfg = {}
    if preset.get("alt"):
        cfg["alt_path"] = preset["alt"]
    row = Channel(
        name=preset["label"][:120],
        kind=preset["kind"],
        secret=secrets.token_urlsafe(18),
        config=cfg,
        text_path=(preset.get("path") or "message.text")[:180],
        reply_url="",
        handoff_note="I'll get a person on this.",
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row.id, True
