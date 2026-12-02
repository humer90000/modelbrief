"""One file you can take to another computer. The password stays where it was set."""

from app.db import (
    CallLog,
    CaseRow,
    Channel,
    Chunk,
    FilterRow,
    Pack,
    Provider,
    Rule,
    Run,
    SeenMail,
    Setting,
    Source,
    Tool,
    get_setting,
    put_setting,
)


def dump_desk(db) -> dict:
    def rows(model, fields):
        out = []
        for row in db.query(model).order_by(model.id).all():
            item = {}
            for name in fields:
                val = getattr(row, name)
                if hasattr(val, "isoformat"):
                    val = val.isoformat()
                item[name] = val
            out.append(item)
        return out

    settings = [{"key": row.key, "value": row.value} for row in db.query(Setting).all()]
    return {
        "kind": "trainer-desk",
        "settings": settings,
        "business_name": get_setting(db, "business_name", ""),
        "filters": rows(FilterRow, ["id", "name", "tool_name", "tool_on", "way", "instrument"]),
        "sources": rows(Source, ["id", "name", "kind", "text", "filter_id", "included"]),
        "chunks": rows(Chunk, ["id", "source_id", "ord", "text", "embedding"]),
        "rules": rows(Rule, ["id", "body", "kind", "status", "source_id", "filter_id", "gate", "words"]),
        "cases": rows(CaseRow, [
            "id", "situation", "outcome", "tag", "source_id", "holdout", "must_have",
            "filter_id", "verdict", "auto_ok", "last_reply",
        ]),
        "packs": rows(Pack, ["id", "n", "note", "body", "filter_id", "tool_name", "files", "live"]),
        "tools": rows(Tool, ["id", "name", "blurb", "url", "method", "enabled"]),
        "channels": rows(Channel, [
            "id", "name", "kind", "secret", "config", "text_path", "reply_url",
            "handoff_note", "enabled", "last_error",
        ]),
        "providers": rows(Provider, ["id", "label", "kind", "base_url", "model", "embed_model", "api_key", "in_use"]),
        "calls": rows(CallLog, ["id", "source", "body", "reply", "action", "version", "ok", "mark", "detail", "filter_id"]),
        "runs": rows(Run, ["id", "pack_id", "provider_id", "passed", "total", "note", "filter_id"]),
    }


def load_desk(db, blob: dict):
    if not isinstance(blob, dict) or blob.get("kind") != "trainer-desk":
        raise ValueError("that file is not a desk copy")
    for model in (SeenMail, CallLog, Run, Chunk, CaseRow, Rule, Pack, Source, Channel, Tool, FilterRow, Provider):
        db.query(model).delete()
    db.commit()
    _put(db, FilterRow, blob.get("filters") or [], ["id", "name", "tool_name", "tool_on", "way", "instrument"])
    _put(db, Source, blob.get("sources") or [], ["id", "name", "kind", "text", "filter_id", "included"])
    _put(db, Chunk, blob.get("chunks") or [], ["id", "source_id", "ord", "text", "embedding"])
    _put(db, Rule, blob.get("rules") or [], ["id", "body", "kind", "status", "source_id", "filter_id", "gate", "words"])
    _put(db, CaseRow, blob.get("cases") or [], [
        "id", "situation", "outcome", "tag", "source_id", "holdout", "must_have",
        "filter_id", "verdict", "auto_ok", "last_reply",
    ])
    _put(db, Pack, blob.get("packs") or [], ["id", "n", "note", "body", "filter_id", "tool_name", "files", "live"])
    _put(db, Tool, blob.get("tools") or [], ["id", "name", "blurb", "url", "method", "enabled"])
    _put(db, Channel, blob.get("channels") or [], [
        "id", "name", "kind", "secret", "config", "text_path", "reply_url", "handoff_note", "enabled", "last_error",
    ])
    _put(db, Provider, blob.get("providers") or [], [
        "id", "label", "kind", "base_url", "model", "embed_model", "api_key", "in_use",
    ])
    _put(db, CallLog, blob.get("calls") or [], [
        "id", "source", "body", "reply", "action", "version", "ok", "mark", "detail", "filter_id",
    ])
    _put(db, Run, blob.get("runs") or [], ["id", "pack_id", "provider_id", "passed", "total", "note", "filter_id"])
    for row in blob.get("settings") or []:
        if not isinstance(row, dict) or not row.get("key"):
            continue
        put_setting(db, str(row["key"])[:80], str(row.get("value") or ""))
    db.commit()


def _put(db, model, rows, fields):
    for item in rows:
        if not isinstance(item, dict):
            continue
        kwargs = {}
        for name in fields:
            if name in item:
                kwargs[name] = item[name]
        if "id" not in kwargs:
            continue
        db.add(model(**kwargs))
    db.commit()
