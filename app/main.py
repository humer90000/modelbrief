import asyncio
import hashlib
import hmac
import json
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.calltool import call_tool, clean_url
from app.connectors import find_connector, list_connectors
from app.catalog import load_job, overview
from app.chats import import_chat, kept_text
from app.gaps import apply_gap, hide_gap, list_gaps, show_gap
from app.instruments import list_instruments, teach
from app.make import create_job
from app.db import (
    ApiKey,
    CallLog,
    CaseRow,
    Channel,
    FilterRow,
    Owner,
    Pack,
    Provider,
    Rule,
    SessionLocal,
    Source,
    Tool,
    check_password,
    get_setting,
    hash_password,
    init_db,
    put_setting,
    read_session,
    sign,
)
from app.ingest import extract, file_kind, sniff
from app.kinds import rule_kind
from app.presets import PRESETS
from app.llm import ModelError, ping
from app.mailer import poll_due
from app.move import dump_desk, load_desk
from app.score import dig
from app.work import (
    business_name,
    compare_answers,
    do_handle,
    inbox,
    index_source,
    learn_from_call,
    learn_snapshot,
    link_tool,
    linked_tool,
    hand_over,
    model_in_use,
    set_way,
    tool_included,
    way_of,
    publish,
    restore_release,
    reindex_all,
    run_drill,
    board,
    suggest_rules,
    try_case,
    try_live,
    use_lines,
)

log = logging.getLogger("trainer")
MAX_UPLOAD = 15 * 1024 * 1024
_STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def _lifespan(app: FastAPI):
    init_db()
    task = asyncio.create_task(_mail_loop())
    yield
    task.cancel()


app = FastAPI(title="Modelbrief", lifespan=_lifespan)


@app.middleware("http")
async def reader_wall(request: Request, call_next):
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return await call_next(request)
    path = request.url.path
    if path in {"/api/login", "/api/logout", "/api/setup"} or path.startswith("/hooks/") or path.startswith("/v1/"):
        return await call_next(request)
    parsed = read_session(request.cookies.get("sid"))
    if parsed and parsed[1] == "reader":
        return JSONResponse({"detail": "a reader cannot change this"}, status_code=403)
    return await call_next(request)


def _poll_once():
    db = SessionLocal()
    try:
        poll_due(db)
    finally:
        db.close()


async def _mail_loop():
    await asyncio.sleep(8)
    while True:
        try:
            # imap on the event loop froze the desk when the mailbox didn't answer
            await asyncio.to_thread(_poll_once)
        except Exception:
            log.exception("mail poll")
        await asyncio.sleep(30)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current(request: Request, db: Session = Depends(get_db)) -> Owner:
    parsed = read_session(request.cookies.get("sid"))
    if parsed is None:
        raise HTTPException(401, "sign in")
    uid, role = parsed
    owner = db.get(Owner, uid)
    if owner is None:
        raise HTTPException(401, "sign in")
    request.state.role = role
    return owner


def _sid(response, owner_id: int, role: str = "owner"):
    response.set_cookie(
        "sid",
        sign(owner_id, role),
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 60,
    )


class PasswordIn(BaseModel):
    password: str


class RuleIn(BaseModel):
    body: str
    kind: str = "fact"
    gate: bool = False
    words: str = ""
    filter_id: int | None = None


class RulePatch(BaseModel):
    body: str | None = None
    kind: str | None = None
    status: str | None = None
    gate: bool | None = None
    words: str | None = None
    filter_id: int | None = None


class CaseIn(BaseModel):
    situation: str = ""
    outcome: str = ""
    tag: str = ""
    holdout: bool = True
    must_have: str = ""
    filter_id: int | None = None


class CasePatch(BaseModel):
    situation: str | None = None
    outcome: str | None = None
    tag: str | None = None
    holdout: bool | None = None
    must_have: str | None = None
    verdict: str | None = None
    filter_id: int | None = None


class PasteIn(BaseModel):
    name: str = "Pasted"
    text: str
    filter_id: int | None = None
    included: bool | None = None


class IncludeIn(BaseModel):
    on: bool = False


class ProviderIn(BaseModel):
    label: str
    kind: str = "openai"
    base_url: str = ""
    model: str = ""
    embed_model: str = ""
    api_key: str = ""


class ChannelIn(BaseModel):
    name: str
    kind: str = "webhook"
    text_path: str = "message.text"
    reply_url: str = ""
    handoff_note: str = "I'll get a person on this."
    config: dict | None = None


class ChannelPatch(BaseModel):
    name: str | None = None
    text_path: str | None = None
    reply_url: str | None = None
    handoff_note: str | None = None
    enabled: bool | None = None
    config: dict | None = None


class SettingsIn(BaseModel):
    target: float | None = None
    public_base: str | None = None


class PublishIn(BaseModel):
    note: str = ""
    filter_id: int | None = None
    anyway: bool = False


class DeskIn(BaseModel):
    business: str | None = None
    lang: str | None = None
    notify_email: str | None = None
    notify_chat: str | None = None
    ready: bool = False


class SuggestIn(BaseModel):
    source_id: int
    filter_id: int | None = None


class FilterIn(BaseModel):
    name: str


class ThingIn(BaseModel):
    name: str
    instrument: str = ""


class ChatIn(BaseModel):
    mine: str = ""
    filter_id: int | None = None


class CompareIn(BaseModel):
    filter_id: int | None = None


class TryIn(BaseModel):
    text: str = ""
    filter_id: int | None = None


class UseIn(BaseModel):
    filter_id: int | None = None


class KeyIn(BaseModel):
    label: str = "backend"


class HandleIn(BaseModel):
    text: str
    meta: dict | None = None
    filter: str = ""


@app.get("/api/status")
def status(db: Session = Depends(get_db)):
    return {"setup": db.query(Owner).count() > 0}


@app.post("/api/setup")
def setup(body: PasswordIn, db: Session = Depends(get_db)):
    if db.query(Owner).count():
        raise HTTPException(400, "already set up")
    if len(body.password) < 8:
        raise HTTPException(400, "use at least 8 characters")
    owner = Owner(password_hash=hash_password(body.password))
    db.add(owner)
    db.commit()
    db.refresh(owner)
    from fastapi.responses import JSONResponse

    res = JSONResponse({"ok": True})
    _sid(res, owner.id)
    return res


@app.post("/api/login")
def login(body: PasswordIn, db: Session = Depends(get_db)):
    owner = db.query(Owner).first()
    role = ""
    if owner is not None and check_password(body.password, owner.password_hash):
        role = "owner"
    elif owner is not None:
        stored = get_setting(db, "reader_hash", "")
        if stored and check_password(body.password, stored):
            role = "reader"
    if not role or owner is None:
        raise HTTPException(401, "wrong password")
    res = JSONResponse({"ok": True, "role": role})
    _sid(res, owner.id, role)
    return res


@app.post("/api/logout")
def logout():
    from fastapi.responses import JSONResponse

    res = JSONResponse({"ok": True})
    res.delete_cookie("sid", httponly=True, samesite="lax")
    return res


@app.get("/api/me")
def me(request: Request, _owner: Owner = Depends(current)):
    return {"ok": True, "role": getattr(request.state, "role", "owner")}


@app.get("/api/settings")
def read_settings(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    raw = get_setting(db, "target", "0.9")
    try:
        target = float(raw)
    except ValueError:
        target = 0.9
    return {"target": target, "public_base": get_setting(db, "public_base", "")}


@app.patch("/api/settings")
def write_settings(body: SettingsIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    if body.target is not None:
        val = body.target
        if val > 1:
            val = val / 100
        val = min(1.0, max(0.1, val))
        put_setting(db, "target", str(val))
    if body.public_base is not None:
        put_setting(db, "public_base", body.public_base.strip().rstrip("/"))
    db.commit()
    return read_settings(db)


@app.get("/api/learn")
def learn(filter_id: int | None = None, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    _need_filter(db, filter_id)
    return learn_snapshot(db, filter_id)


@app.get("/api/sources")
def list_sources(
    filter_id: int | None = None,
    main: bool = False,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    _need_filter(db, filter_id)
    rows = _listed(db.query(Source), Source.filter_id, filter_id, main).order_by(Source.id.desc()).all()
    return [_source_out(db, s) for s in rows]


async def _read_upload(file: UploadFile) -> bytes:
    # the old read took the whole body, then noticed it was over 15mb
    if file.size is not None and file.size > MAX_UPLOAD:
        raise HTTPException(413, "file is too big (15mb)")
    chunks = []
    got = 0
    while True:
        block = await file.read(1024 * 1024)
        if not block:
            break
        got += len(block)
        if got > MAX_UPLOAD:
            raise HTTPException(413, "file is too big (15mb)")
        chunks.append(block)
    return b"".join(chunks)


@app.post("/api/sources/file")
async def upload_source(
    file: UploadFile = File(...),
    filter_id: int | None = Form(None),
    included: str = Form("1"),
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    raw = await _read_upload(file)
    name = (file.filename or "upload").replace("\\", "/").split("/")[-1][:240]
    try:
        text = extract(name, raw)
    except Exception as exc:
        raise HTTPException(400, f"could not read that file: {exc.__class__.__name__}") from exc
    text = kept_text(text)
    if not text:
        raise HTTPException(400, "nothing to read in that file")
    src = Source(
        name=name or "upload",
        kind=file_kind(name, raw),
        text=text,
        filter_id=_need_filter(db, filter_id),
        included=included.strip().lower() not in {"0", "false", "no"},
    )
    db.add(src)
    db.commit()
    db.refresh(src)
    index_source(db, src)
    return _source_out(db, src)


def _one_text(db: Session, name: str, raw: bytes) -> tuple[str, str, bool]:
    kind = sniff(name, raw)
    if kind == "image":
        from app.bring import see_image
        from app.work import model_in_use

        return see_image(model_in_use(db), name, raw), "picture", False
    if kind == "audio":
        from app.bring import hear
        from app.work import model_in_use

        return hear(model_in_use(db), name, raw), "voice", False
    return extract(name, raw), file_kind(name, raw), True


@app.post("/api/sources/files")
async def upload_sources(
    file: list[UploadFile] = File(...),
    filter_id: int | None = Form(None),
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    if not file:
        raise HTTPException(400, "no files")
    filt = _need_filter(db, filter_id)
    saved = []
    skipped = []
    cases = 0
    pile = file[:30]
    if len(file) > 30:
        skipped.append({"name": "", "reason": "stopped after 30 files"})
    for file in pile:
        name = (file.filename or "upload").replace("\\", "/").split("/")[-1][:240] or "upload"
        try:
            raw = await _read_upload(file)
            text, kind, included = _one_text(db, name, raw)
        except HTTPException as exc:
            skipped.append({"name": name, "reason": str(exc.detail)})
            continue
        except ModelError as exc:
            skipped.append({"name": name, "reason": str(exc)[:180]})
            continue
        except Exception:
            skipped.append({"name": name, "reason": "could not read it"})
            continue
        text = kept_text(text)
        if not text:
            skipped.append({"name": name, "reason": "nothing to read"})
            continue
        src = Source(
            name=name,
            kind=kind,
            text=text,
            filter_id=filt,
            included=included,
        )
        db.add(src)
        db.commit()
        db.refresh(src)
        index_source(db, src)
        learned = 0
        if included:
            try:
                learned = import_chat(db, src, "", filt)["added_cases"]
            except ValueError:
                learned = 0
        cases += learned
        saved.append(_source_out(db, src))
    return {"saved": saved, "skipped": skipped, "cases": cases}


@app.get("/api/sources/{source_id}")
def read_source(source_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    src = db.get(Source, source_id)
    if src is None:
        raise HTTPException(404, "missing")
    body = src.text or ""
    out = _source_out(db, src)
    out["text"] = body[:12000]
    out["clipped"] = len(body) > 12000
    return out


@app.post("/api/sources/{source_id}/chat")
def chat_source(source_id: int, body: ChatIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    src = db.get(Source, source_id)
    if src is None:
        raise HTTPException(404, "missing")
    filt = _need_filter(db, body.filter_id)
    try:
        return import_chat(db, src, body.mine, filt)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/sources/paste")
def paste_source(body: PasteIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    text = (body.text or "").replace("\x00", "").strip()
    if not text:
        raise HTTPException(400, "nothing to paste")
    src = Source(
        name=(body.name or "Pasted")[:240],
        kind="paste",
        text=kept_text(text),
        filter_id=_need_filter(db, body.filter_id),
        included=True if body.included is None else bool(body.included),
    )
    db.add(src)
    db.commit()
    db.refresh(src)
    index_source(db, src)
    return _source_out(db, src)


class UrlIn(BaseModel):
    url: str = ""
    filter_id: int | None = None


def _save_brought(db: Session, name: str, kind: str, text: str, filter_id: int | None) -> dict:
    src = Source(
        name=(name or kind)[:240],
        kind=kind,
        text=text[:180_000],
        filter_id=_need_filter(db, filter_id),
        included=False,
    )
    db.add(src)
    db.commit()
    db.refresh(src)
    index_source(db, src)
    return _source_out(db, src)


@app.post("/api/sources/url")
def source_url(body: UrlIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    from app.bring import read_site

    try:
        text = read_site(body.url)
    except (ValueError, ModelError) as exc:
        raise HTTPException(400, str(exc)) from exc
    host = (body.url or "").split("/")[2][:80] if "://" in (body.url or "") else "page"
    return _save_brought(db, host, "page", text, body.filter_id)


@app.post("/api/sources/post")
def source_post(body: UrlIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    from app.bring import read_post

    try:
        text = read_post(body.url)
    except (ValueError, ModelError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return _save_brought(db, "post", "post", text, body.filter_id)


@app.post("/api/sources/picture")
async def source_picture(
    file: UploadFile = File(...),
    filter_id: int | None = Form(None),
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    from app.bring import see_image
    from app.work import model_in_use

    raw = await _read_upload(file)
    name = (file.filename or "picture.png").replace("\\", "/").split("/")[-1][:240]
    try:
        text = see_image(model_in_use(db), name, raw)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _save_brought(db, name, "picture", text, filter_id)


@app.post("/api/sources/voice")
async def source_voice(
    file: UploadFile = File(...),
    filter_id: int | None = Form(None),
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    from app.bring import hear
    from app.work import model_in_use

    raw = await _read_upload(file)
    name = (file.filename or "note.wav").replace("\\", "/").split("/")[-1][:240]
    try:
        text = hear(model_in_use(db), name, raw)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _save_brought(db, name, "voice", text, filter_id)


@app.post("/api/sources/{source_id}/include")
def include_source(source_id: int, body: IncludeIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    src = db.get(Source, source_id)
    if src is None:
        raise HTTPException(404, "missing")
    src.included = bool(body.on)
    db.commit()
    return _source_out(db, src)


@app.delete("/api/sources/{source_id}")
def delete_source(source_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    from app.db import Chunk

    src = db.get(Source, source_id)
    if src is None:
        raise HTTPException(404, "missing")
    db.query(Chunk).filter(Chunk.source_id == src.id).delete()
    db.delete(src)
    db.commit()
    return {"ok": True}


@app.post("/api/index")
def rebuild_index(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    n = reindex_all(db)
    return {"chunks": n}


@app.get("/api/board")
def get_board(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    return board(db)


@app.post("/api/things")
def open_thing(body: ThingIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    from app.instruments import list_instruments, teach

    name = " ".join((body.name or "").split())
    if len(name) < 2 or len(name) > 40:
        raise HTTPException(400, "name should be 2 to 40 characters")
    if name.lower() in {"main", "default"}:
        raise HTTPException(400, "that name is the main pile")
    starter = (body.instrument or "").strip()
    if starter and all(item["id"] != starter for item in list_instruments()):
        raise HTTPException(400, "no such starter")
    row = db.query(FilterRow).filter(FilterRow.name.ilike(name)).first()
    created = row is None
    added_rules = 0
    added_cases = 0
    if row is None:
        row = FilterRow(name=name, instrument=starter)
        db.add(row)
        db.commit()
        db.refresh(row)
        if starter:
            loaded = teach(db, starter, row.id)
            added_rules = loaded["added_rules"]
            added_cases = loaded["added_cases"]
    elif starter and not (row.instrument or "").strip():
        row.instrument = starter
        db.commit()
    return {
        "id": row.id,
        "name": row.name,
        "created": created,
        "instrument": row.instrument or "",
        "added_rules": added_rules,
        "added_cases": added_cases,
    }


@app.get("/api/filters")
def list_filters(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    rows = db.query(FilterRow).order_by(FilterRow.id).all()
    return [{"id": row.id, "name": row.name} for row in rows]


@app.post("/api/filters")
def add_filter(body: FilterIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    name = " ".join((body.name or "").split())
    if len(name) < 2 or len(name) > 40:
        raise HTTPException(400, "name should be 2 to 40 characters")
    if name.lower() in {"main", "default"}:
        raise HTTPException(400, "that name is the main pile")
    taken = db.query(FilterRow).filter(FilterRow.name.ilike(name)).first()
    if taken:
        raise HTTPException(400, "that filter already exists")
    row = FilterRow(name=name)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name}


@app.delete("/api/filters/{filter_id}")
def delete_filter(filter_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    row = db.get(FilterRow, filter_id)
    if row is None:
        raise HTTPException(404, "no such filter")
    moved_rules = db.query(Rule).filter(Rule.filter_id == row.id).update({Rule.filter_id: None}, synchronize_session=False)
    moved_cases = db.query(CaseRow).filter(CaseRow.filter_id == row.id).update({CaseRow.filter_id: None}, synchronize_session=False)
    db.query(Source).filter(Source.filter_id == row.id).update({Source.filter_id: None}, synchronize_session=False)
    db.query(Pack).filter(Pack.filter_id == row.id, Pack.live == True).update({Pack.live: False}, synchronize_session=False)
    db.delete(row)
    db.commit()
    return {"ok": True, "moved_rules": moved_rules, "moved_cases": moved_cases}


@app.get("/api/jobs")
def list_jobs(_o: Owner = Depends(current)):
    return overview()


@app.get("/api/instruments")
def instruments(_o: Owner = Depends(current)):
    return list_instruments()


@app.post("/api/instruments/{instrument_id}/teach")
def teach_instrument(
    instrument_id: str,
    filter_id: int | None = None,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    _need_filter(db, filter_id)
    try:
        return teach(db, instrument_id, filter_id)
    except KeyError:
        raise HTTPException(404, "no such instrument") from None


@app.post("/api/jobs/{job_id}/load")
def take_job(
    job_id: str,
    filter_id: int | None = None,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    _need_filter(db, filter_id)
    try:
        return load_job(db, job_id, filter_id)
    except KeyError:
        raise HTTPException(404, "no such job") from None


@app.post("/api/jobs/{job_id}/create")
def make_job(job_id: str, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        return create_job(db, job_id)
    except KeyError:
        raise HTTPException(404, "no such job") from None


class GapIn(BaseModel):
    choice: str = ""


@app.get("/api/gaps")
def gaps(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    return list_gaps(db)


@app.post("/api/gaps/{gap_id}")
def put_gap(gap_id: str, body: GapIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        return apply_gap(db, gap_id, body.choice)
    except KeyError:
        raise HTTPException(404, "no such offer") from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/gaps/{gap_id}/hide")
def dismiss_gap(gap_id: str, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        hide_gap(db, gap_id)
    except KeyError:
        raise HTTPException(404, "no such offer") from None
    return {"ok": True}


@app.post("/api/gaps/{gap_id}/show")
def restore_gap(gap_id: str, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        show_gap(db, gap_id)
    except KeyError:
        raise HTTPException(404, "no such offer") from None
    return {"ok": True}


class ToolIn(BaseModel):
    name: str
    blurb: str = ""
    url: str
    method: str = "post"


class ConnectorIn(BaseModel):
    url: str


class LinkIn(BaseModel):
    filter_id: int | None = None
    name: str = ""
    on: bool | None = None


class WayIn(BaseModel):
    filter_id: int | None = None
    way: str = ""


class LearnCallIn(BaseModel):
    line: str = ""


@app.get("/api/connectors")
def get_connectors(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    saved = {row.name: _tool_out(row) for row in db.query(Tool).all()}
    return list_connectors(saved)


@app.post("/api/connectors/{connector_id}")
def save_connector(connector_id: str, body: ConnectorIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        item = find_connector(connector_id)
        url = clean_url(body.url)
    except KeyError:
        raise HTTPException(404, "no such connector") from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    row = db.query(Tool).filter(Tool.name == item["name"]).first()
    if row is None:
        row = Tool(name=item["name"], blurb=item["blurb"][:240], url=url, method="post", enabled=True)
        db.add(row)
    else:
        row.url = url
        row.blurb = item["blurb"][:240]
        row.method = "post"
        row.enabled = True
    db.commit()
    db.refresh(row)
    return _tool_out(row)


@app.post("/api/connectors/{connector_id}/try")
def try_connector(connector_id: str, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        item = find_connector(connector_id)
    except KeyError:
        raise HTTPException(404, "no such connector") from None
    row = db.query(Tool).filter(Tool.name == item["name"], Tool.enabled == True).first()
    if row is None:
        raise HTTPException(400, "save the address first")
    try:
        detail = call_tool(row.url, row.method, row.name, dict(item["ping"]), "ping")
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "detail": detail}


@app.get("/api/link")
def get_link(
    filter_id: int | None = None,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    _need_filter(db, filter_id)
    return {"name": linked_tool(db, filter_id), "on": tool_included(db, filter_id), "way": way_of(db, filter_id)}


@app.post("/api/link")
def put_link(body: LinkIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        return link_tool(db, body.filter_id, body.name, body.on)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/way")
def put_way(body: WayIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        return set_way(db, body.filter_id, body.way)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/hand")
def put_hand(body: WayIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        return hand_over(db, body.filter_id)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/calls/{call_id}/learn")
def learn_call(call_id: int, body: LearnCallIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        return learn_from_call(db, call_id, body.line)
    except ModelError as exc:
        status = 404 if str(exc) == "missing call" else 400
        raise HTTPException(status, str(exc)) from exc


@app.get("/api/tools")
def list_tools(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    rows = db.query(Tool).order_by(Tool.id.desc()).all()
    return [_tool_out(row) for row in rows]


@app.post("/api/tools")
def add_tool(body: ToolIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    name = _tool_name(body.name)
    if db.query(Tool).filter(Tool.name == name).first():
        raise HTTPException(400, "that tool name is already used")
    try:
        url = clean_url(body.url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    method = "get" if (body.method or "").lower() == "get" else "post"
    row = Tool(name=name, blurb=(body.blurb or "")[:240], url=url, method=method, enabled=True)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _tool_out(row)


@app.delete("/api/tools/{tool_id}")
def delete_tool(tool_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    row = db.get(Tool, tool_id)
    if row is None:
        raise HTTPException(404, "missing")
    db.delete(row)
    db.commit()
    return {"ok": True}


@app.get("/api/presets")
def list_presets(_o: Owner = Depends(current)):
    return PRESETS


@app.get("/api/rules")
def list_rules(
    filter_id: int | None = None,
    main: bool = False,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    rows = _listed(db.query(Rule), Rule.filter_id, filter_id, main).order_by(Rule.id.desc()).all()
    return [_rule_out(r) for r in rows]


@app.post("/api/rules")
def add_rule(body: RuleIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    text = body.body.strip()
    if len(text) < 4:
        raise HTTPException(400, "rule is too short")
    rule = Rule(
        body=text,
        kind=_kind(body.kind),
        status="live",
        filter_id=_need_filter(db, body.filter_id),
        gate=bool(body.gate),
        words=_words(body.words),
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _rule_out(rule)


@app.patch("/api/rules/{rule_id}")
def patch_rule(rule_id: int, body: RulePatch, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    rule = db.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(404, "missing")
    if body.body is not None:
        text = body.body.strip()
        if len(text) < 4:
            raise HTTPException(400, "rule is too short")
        rule.body = text
    if body.kind is not None:
        rule.kind = _kind(body.kind)
    if body.status is not None:
        if body.status not in {"draft", "live", "shelved"}:
            raise HTTPException(400, "bad status")
        rule.status = body.status
    if body.gate is not None:
        rule.gate = bool(body.gate)
    if body.words is not None:
        rule.words = _words(body.words)
    if "filter_id" in body.model_fields_set:
        rule.filter_id = _need_filter(db, body.filter_id)
    db.commit()
    return _rule_out(rule)


@app.delete("/api/rules/{rule_id}")
def delete_rule(rule_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    rule = db.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(404, "missing")
    db.delete(rule)
    db.commit()
    return {"ok": True}


@app.post("/api/rules/suggest")
def draft_rules(body: SuggestIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        _need_filter(db, body.filter_id)
        added, parsed = suggest_rules(db, body.source_id, body.filter_id)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"added": added, "parsed": parsed}


@app.get("/api/cases")
def list_cases(
    filter_id: int | None = None,
    main: bool = False,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    rows = _listed(db.query(CaseRow), CaseRow.filter_id, filter_id, main).order_by(CaseRow.id.desc()).all()
    return [_case_out(c) for c in rows]


@app.post("/api/cases")
def add_case(body: CaseIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    situation = body.situation.strip()
    outcome = body.outcome.strip()
    if len(situation) < 2 or len(outcome) < 2:
        raise HTTPException(400, "a case needs a situation and the outcome you wanted")
    case = CaseRow(
        situation=situation,
        outcome=outcome,
        tag=body.tag.strip()[:80],
        holdout=body.holdout,
        must_have=body.must_have.strip()[:240],
        filter_id=_need_filter(db, body.filter_id),
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return _case_out(case)


@app.patch("/api/cases/{case_id}")
def patch_case(case_id: int, body: CasePatch, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    case = db.get(CaseRow, case_id)
    if case is None:
        raise HTTPException(404, "missing")
    if body.situation is not None:
        case.situation = body.situation
    if body.outcome is not None:
        case.outcome = body.outcome
    if body.tag is not None:
        case.tag = body.tag.strip()[:80]
    if body.holdout is not None:
        case.holdout = body.holdout
    if body.must_have is not None:
        case.must_have = body.must_have.strip()[:240]
    if body.verdict is not None:
        if body.verdict == "":
            case.verdict = None
        elif body.verdict in {"ok", "bad"}:
            case.verdict = body.verdict
        else:
            raise HTTPException(400, "verdict is ok or bad")
    if "filter_id" in body.model_fields_set:
        case.filter_id = _need_filter(db, body.filter_id)
    db.commit()
    return _case_out(case)


@app.delete("/api/cases/{case_id}")
def delete_case(case_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    case = db.get(CaseRow, case_id)
    if case is None:
        raise HTTPException(404, "missing")
    db.delete(case)
    db.commit()
    return {"ok": True}


@app.post("/api/cases/{case_id}/try")
def run_one(case_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        case = try_case(db, case_id)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _case_out(case)


@app.post("/api/cases/from-call/{call_id}")
def case_from_call(
    call_id: int,
    filter_id: int | None = None,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    call = db.get(CallLog, call_id)
    if call is None:
        raise HTTPException(404, "missing")
    situation = (call.body or "").strip()
    if len(situation) < 2:
        raise HTTPException(400, "that call had no text")
    wanted = situation.lower()
    existing = next(
        (row for row in db.query(CaseRow).all() if (row.situation or "").strip().lower() == wanted),
        None,
    )
    if existing is not None:
        out = _case_out(existing)
        out["created"] = False
        return out
    case = CaseRow(
        situation=situation,
        outcome="",
        holdout=True,
        last_reply=call.reply or "",
        filter_id=_need_filter(db, filter_id),
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    out = _case_out(case)
    out["created"] = True
    return out


@app.post("/api/use")
def use_drafts(body: UseIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        turned = use_lines(db, body.filter_id)
    except ModelError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"turned": turned}


@app.post("/api/try")
def try_text(body: TryIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    text = (body.text or "").strip()
    if len(text) < 2:
        raise HTTPException(400, "write the message")
    _need_filter(db, body.filter_id)
    try:
        return try_live(db, text, body.filter_id)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/drill")
def drill(filter_id: int | None = None, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        _need_filter(db, filter_id)
        return run_drill(db, filter_id)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/publish")
def do_publish(body: PublishIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        _need_filter(db, body.filter_id)
        pack = publish(db, body.note, body.filter_id, anyway=body.anyway)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"version": pack.n, "filter_id": pack.filter_id}


@app.post("/api/restore")
def do_restore(body: PublishIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        _need_filter(db, body.filter_id)
        pack = restore_release(db, body.filter_id)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"version": pack.n, "filter_id": pack.filter_id}


@app.get("/api/inbox")
def get_inbox(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    return inbox(db)


def _desk_out(db: Session) -> dict:
    provider = model_in_use(db)
    used = db.query(Rule).count() or db.query(Channel).count() or db.query(Provider).count()
    named = get_setting(db, "business_name", "").strip()
    return {
        "ready": get_setting(db, "desk_ready", "") == "1" or bool(used),
        "business": named,
        "shown": business_name(db),
        "lang": get_setting(db, "customer_lang", ""),
        "model": provider.label if provider else "",
        "public_base": get_setting(db, "public_base", ""),
        "notify_email": get_setting(db, "notify_email", ""),
        "notify_chat": get_setting(db, "notify_chat", ""),
    }


@app.get("/api/desk")
def get_desk(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    return _desk_out(db)


@app.post("/api/desk")
def save_desk(body: DeskIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    if body.business is not None:
        name = body.business.strip()
        if len(name) < 2 or len(name) > 40:
            raise HTTPException(400, "name the business in a few words")
        put_setting(db, "business_name", name)
    if body.lang is not None:
        put_setting(db, "customer_lang", body.lang.strip()[:40])
    if body.notify_email is not None:
        put_setting(db, "notify_email", body.notify_email.strip()[:180])
    if body.notify_chat is not None:
        put_setting(db, "notify_chat", body.notify_chat.strip()[:40])
    if body.ready:
        put_setting(db, "desk_ready", "1")
    db.commit()
    return _desk_out(db)


@app.post("/api/reader")
def save_reader(body: PasswordIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    if len(body.password) < 8:
        raise HTTPException(400, "use at least 8 characters")
    put_setting(db, "reader_hash", hash_password(body.password))
    db.commit()
    return {"ok": True}


@app.get("/api/backup")
def get_backup(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    return dump_desk(db)


@app.post("/api/backup")
def put_backup(body: dict, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        load_desk(db, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


@app.post("/api/compare")
def do_compare(body: CompareIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    try:
        _need_filter(db, body.filter_id)
        return compare_answers(db, body.filter_id)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/providers")
def list_providers(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    rows = db.query(Provider).order_by(Provider.id.desc()).all()
    return [_provider_out(p) for p in rows]


@app.post("/api/providers")
def add_provider(body: ProviderIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    kind = "anthropic" if body.kind == "anthropic" else "openai"
    base = body.base_url.strip() or (
        "https://api.anthropic.com" if kind == "anthropic" else "https://api.openai.com/v1"
    )
    if not base.startswith("http"):
        raise HTTPException(400, "base url should start with http")
    row = Provider(
        label=(body.label or "Model").strip()[:120],
        kind=kind,
        base_url=base,
        model=body.model.strip(),
        embed_model=body.embed_model.strip(),
        api_key=body.api_key.strip(),
        in_use=db.query(Provider).filter(Provider.in_use == True).count() == 0,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    from app.work import forget_reach

    forget_reach()
    return _provider_out(row)


@app.post("/api/providers/{provider_id}/use")
def use_provider(provider_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    row = db.get(Provider, provider_id)
    if row is None:
        raise HTTPException(404, "missing")
    db.query(Provider).update({Provider.in_use: False})
    row.in_use = True
    db.commit()
    from app.work import forget_reach

    forget_reach()
    return _provider_out(row)


@app.post("/api/providers/{provider_id}/ping")
def ping_provider(provider_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    row = db.get(Provider, provider_id)
    if row is None:
        raise HTTPException(404, "missing")
    from app.work import remember_reach

    ok, detail = ping(row)
    remember_reach(row.id, ok)
    return {"ok": ok, "detail": detail}


@app.delete("/api/providers/{provider_id}")
def delete_provider(provider_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    row = db.get(Provider, provider_id)
    if row is None:
        raise HTTPException(404, "missing")
    db.delete(row)
    db.commit()
    from app.work import forget_reach

    forget_reach(row.id)
    return {"ok": True}


@app.get("/api/channels")
def list_channels(request: Request, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    rows = db.query(Channel).order_by(Channel.id.desc()).all()
    return [_channel_out(request, db, c) for c in rows]


@app.post("/api/channels")
def add_channel(body: ChannelIn, request: Request, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    kind = body.kind if body.kind in {"webhook", "telegram", "email", "whatsapp", "instagram", "facebook", "slack", "sms"} else "webhook"
    cfg = dict(body.config or {})
    row = Channel(
        name=(body.name or kind)[:120],
        kind=kind,
        secret=secrets.token_urlsafe(18),
        config=cfg,
        text_path=(body.text_path or "message.text")[:180],
        reply_url=body.reply_url.strip(),
        handoff_note=(body.handoff_note or "I'll get a person on this.")[:240],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _channel_out(request, db, row)


@app.patch("/api/channels/{channel_id}")
def patch_channel(
    channel_id: int,
    body: ChannelPatch,
    request: Request,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    row = db.get(Channel, channel_id)
    if row is None:
        raise HTTPException(404, "missing")
    if body.name is not None:
        row.name = body.name[:120]
    if body.text_path is not None:
        row.text_path = body.text_path[:180]
    if body.reply_url is not None:
        row.reply_url = body.reply_url.strip()
    if body.handoff_note is not None:
        row.handoff_note = body.handoff_note[:240]
    if body.enabled is not None:
        row.enabled = body.enabled
    if body.config is not None:
        merged = dict(row.config or {})
        for key, val in body.config.items():
            if isinstance(val, str) and val.startswith("•••"):
                continue
            if val == "" and key in {"password", "bot_token"}:
                continue
            merged[key] = val
        row.config = merged
    db.commit()
    return _channel_out(request, db, row)


@app.delete("/api/channels/{channel_id}")
def delete_channel(channel_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    row = db.get(Channel, channel_id)
    if row is None:
        raise HTTPException(404, "missing")
    db.delete(row)
    db.commit()
    return {"ok": True}


@app.post("/api/channels/{channel_id}/telegram")
def register_telegram(
    channel_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _o: Owner = Depends(current),
):
    row = db.get(Channel, channel_id)
    if row is None or row.kind != "telegram":
        raise HTTPException(404, "not a telegram channel")
    token = (row.config or {}).get("bot_token") or ""
    if not token:
        raise HTTPException(400, "bot token is missing")
    url = _public_base(request, db) + f"/hooks/{row.id}/{row.secret}"
    try:
        res = httpx.post(
            f"https://api.telegram.org/bot{token}/setWebhook",
            json={"url": url},
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(400, str(exc)[:200]) from exc
    if res.status_code >= 400 or not res.json().get("ok"):
        raise HTTPException(400, res.text[:200])
    return {"ok": True, "url": url}


@app.get("/api/keys")
def list_keys(db: Session = Depends(get_db), _o: Owner = Depends(current)):
    rows = db.query(ApiKey).order_by(ApiKey.id.desc()).all()
    return [{"id": k.id, "label": k.label, "prefix": k.prefix, "created": k.created.isoformat()} for k in rows]


@app.post("/api/keys")
def add_key(body: KeyIn, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    raw = "tnr_" + secrets.token_urlsafe(24)
    row = ApiKey(
        label=(body.label or "backend")[:120],
        prefix=raw[:8],
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "label": row.label, "prefix": row.prefix, "token": raw}


@app.delete("/api/keys/{key_id}")
def delete_key(key_id: int, db: Session = Depends(get_db), _o: Owner = Depends(current)):
    row = db.get(ApiKey, key_id)
    if row is None:
        raise HTTPException(404, "missing")
    db.delete(row)
    db.commit()
    return {"ok": True}


@app.post("/v1/handle")
def handle(body: HandleIn, request: Request, db: Session = Depends(get_db)):
    _check_bearer(request, db)
    meta = body.meta or {}
    source = str(meta.get("from") or "api")[:80]
    name = (body.filter or "").strip() or str(meta.get("filter") or "")
    return do_handle(db, body.text, source=source, filter_name=name)


def _hook_row(channel_id: int, secret: str, db: Session) -> Channel:
    row = db.get(Channel, channel_id)
    if row is None or not row.enabled or not _same(row.secret, secret):
        raise HTTPException(404, "not found")
    return row


@app.get("/hooks/{channel_id}/{secret}")
def hook_check(channel_id: int, secret: str, request: Request, db: Session = Depends(get_db)):
    row = _hook_row(channel_id, secret, db)
    mode = request.query_params.get("hub.mode") or ""
    if mode == "subscribe":
        token = request.query_params.get("hub.verify_token") or ""
        if not _same(token, row.secret):
            raise HTTPException(403, "verify token does not match")
        return PlainTextResponse(request.query_params.get("hub.challenge") or "")
    return {"ok": True}


@app.post("/hooks/{channel_id}/{secret}")
async def hook(channel_id: int, secret: str, request: Request, db: Session = Depends(get_db)):
    row = _hook_row(channel_id, secret, db)
    raw = await request.body()
    if not raw.strip():
        raise HTTPException(400, "empty body")
    ctype = (request.headers.get("content-type") or "").lower()
    try:
        if "application/x-www-form-urlencoded" in ctype:
            payload = dict(parse_qsl(raw.decode("utf-8", "replace"), keep_blank_values=False))
        elif "application/json" in ctype or raw[:1] in (b"{", b"["):
            payload = json.loads(raw)
        else:
            raise ValueError("type")
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "expected json or a form") from exc
    if isinstance(payload, dict) and payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge")}
    text = dig(payload, row.text_path) if isinstance(payload, (dict, list)) else None
    if not text:
        alt = str((row.config or {}).get("alt_path") or "")
        if alt:
            text = dig(payload, alt)
    if not text and row.kind == "telegram" and isinstance(payload, dict):
        # photos land on caption, the text path misses them
        text = dig(payload, "message.caption")
    if not text:
        return {"ok": True, "skipped": True}
    from datetime import datetime, timezone

    row.last_in = datetime.now(timezone.utc)
    db.commit()
    pinned = str((row.config or {}).get("filter") or "")
    result = do_handle(db, text, source=f"{row.kind}:{row.name}", filter_name=pinned)
    _deliver(db, row, payload if isinstance(payload, dict) else {}, result)
    return result


def _deliver(db: Session, row: Channel, payload: dict, result: dict):
    from app.outbox import send_back

    text = result.get("text") or ""
    if not text and result.get("action") == "handoff":
        text = row.handoff_note or ""
    err = send_back(row.kind, row.config or {}, payload, text)
    if err:
        row.last_error = err[:240]
        db.commit()
    if row.reply_url and text:
        try:
            httpx.post(
                row.reply_url,
                json={
                    "text": text,
                    "action": result.get("action"),
                    "version": result.get("version") or 0,
                    "channel_id": row.id,
                    "rule": (result.get("rule") or {}).get("kind") or "",
                },
                timeout=20,
            )
        except httpx.HTTPError:
            log.exception("reply url")


def _check_bearer(request: Request, db: Session):
    header = request.headers.get("authorization") or ""
    if not header.lower().startswith("bearer "):
        raise HTTPException(401, "missing key")
    raw = header.split(" ", 1)[1].strip()
    digest = hashlib.sha256(raw.encode()).hexdigest()
    found = db.query(ApiKey).filter(ApiKey.token_hash == digest).first()
    if found is None:
        raise HTTPException(401, "bad key")


def _public_base(request: Request, db: Session) -> str:
    saved = get_setting(db, "public_base", "").rstrip("/")
    if saved:
        return saved
    return str(request.base_url).rstrip("/")


def _source_out(db: Session, src: Source) -> dict:
    from app.db import Chunk

    chunks = db.query(Chunk).filter(Chunk.source_id == src.id).count()
    return {
        "id": src.id,
        "name": src.name,
        "kind": src.kind,
        "chars": len(src.text or ""),
        "chunks": chunks,
        "filter_id": src.filter_id,
        "included": bool(src.included) if src.included is not None else True,
        "created": src.created.isoformat(),
    }


def _rule_out(rule: Rule) -> dict:
    return {
        "id": rule.id,
        "body": rule.body,
        "kind": rule.kind,
        "status": rule.status,
        "source_id": rule.source_id,
        "filter_id": rule.filter_id,
        "gate": bool(rule.gate),
        "words": rule.words or "",
    }


def _case_out(case: CaseRow) -> dict:
    return {
        "id": case.id,
        "situation": case.situation,
        "outcome": case.outcome,
        "tag": case.tag,
        "holdout": case.holdout,
        "must_have": case.must_have,
        "verdict": case.verdict,
        "auto_ok": case.auto_ok,
        "last_reply": case.last_reply or "",
        "filter_id": case.filter_id,
        "source_id": case.source_id,
    }


def _provider_out(row: Provider) -> dict:
    return {
        "id": row.id,
        "label": row.label,
        "kind": row.kind,
        "base_url": row.base_url,
        "model": row.model,
        "embed_model": row.embed_model,
        "in_use": row.in_use,
        "key_hint": _mask(row.api_key),
    }


def _channel_out(request: Request, db: Session, row: Channel) -> dict:
    base = _public_base(request, db)
    cfg = dict(row.config or {})
    safe = {}
    for key, val in cfg.items():
        if key in {"password", "bot_token"} and isinstance(val, str):
            safe[key] = _mask(val)
        else:
            safe[key] = val
    return {
        "id": row.id,
        "name": row.name,
        "kind": row.kind,
        "enabled": row.enabled,
        "text_path": row.text_path,
        "reply_url": row.reply_url,
        "handoff_note": row.handoff_note,
        "config": safe,
        "hook_url": f"{base}/hooks/{row.id}/{row.secret}",
        "last_error": row.last_error or "",
        "last_in": row.last_in.isoformat() if row.last_in else "",
    }


def _same(a: str, b: str) -> bool:
    if len(a) != len(b):
        return False
    return hmac.compare_digest(a, b)


def _mask(value: str) -> str:
    if not value:
        return ""
    if len(value) < 6:
        return "•••"
    return "•••" + value[-4:]


def _kind(value: str) -> str:
    return rule_kind(value)


def _need_filter(db: Session, filter_id: int | None) -> int | None:
    if not filter_id:
        return None
    if db.get(FilterRow, filter_id) is None:
        raise HTTPException(404, "no such filter")
    return filter_id


def _listed(query, column, filter_id: int | None, main: bool):
    if filter_id:
        return query.filter(column == filter_id)
    if main:
        return query.filter(column.is_(None))
    return query


def _words(value: str) -> str:
    return " ".join((value or "").split())[:240]


def _tool_name(value: str) -> str:
    name = (value or "").strip().lower()
    ok = len(name) >= 2 and len(name) <= 32 and name[0].isalpha()
    ok = ok and all(ch.isalnum() or ch == "_" for ch in name)
    if not ok:
        raise HTTPException(400, "name should be a short word")
    return name


def _tool_out(row: Tool) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "blurb": row.blurb,
        "url": row.url,
        "method": row.method,
        "enabled": row.enabled,
        "last_note": row.last_note or "",
        "last_at": row.last_at.isoformat() if row.last_at else "",
    }


def _mount_ui():
    index = _STATIC / "index.html"
    if not index.exists():
        return

    @app.get("/")
    def root():
        return FileResponse(index)

    app.mount("/", StaticFiles(directory=_STATIC), name="ui")


_mount_ui()
