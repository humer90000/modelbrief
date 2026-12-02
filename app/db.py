import hashlib
import hmac
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.types import JSON

DATA = Path(os.environ.get("DATA_DIR", "data"))
DATA.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{(DATA / 'trainer.db').as_posix()}")

_connect = {}
if DATABASE_URL.startswith("sqlite"):
    _connect["check_same_thread"] = False

engine = create_engine(DATABASE_URL, connect_args=_connect)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def _now():
    return datetime.now(timezone.utc)


class Owner(Base):
    __tablename__ = "owners"
    id: Mapped[int] = mapped_column(primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class Provider(Base):
    __tablename__ = "providers"
    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20))  # openai | anthropic
    base_url: Mapped[str] = mapped_column(String(300), default="")
    model: Mapped[str] = mapped_column(String(160), default="")
    embed_model: Mapped[str] = mapped_column(String(160), default="")
    api_key: Mapped[str] = mapped_column(Text, default="")
    in_use: Mapped[bool] = mapped_column(Boolean, default=False)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(240))
    kind: Mapped[str] = mapped_column(String(20), default="file")
    text: Mapped[str] = mapped_column(Text, default="")
    filter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    included: Mapped[bool] = mapped_column(Boolean, default=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    ord: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text, default="")
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)


class FilterRow(Base):
    __tablename__ = "filters"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    tool_name: Mapped[str] = mapped_column(String(32), default="")
    tool_on: Mapped[bool] = mapped_column(Boolean, default=False)
    way: Mapped[str] = mapped_column(String(16), default="")
    instrument: Mapped[str] = mapped_column(String(32), default="")
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Rule(Base):
    __tablename__ = "rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), default="fact")
    status: Mapped[str] = mapped_column(String(20), default="draft")
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"), nullable=True)
    filter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gate: Mapped[bool] = mapped_column(Boolean, default=False)
    words: Mapped[str] = mapped_column(Text, default="")
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CaseRow(Base):
    __tablename__ = "cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    situation: Mapped[str] = mapped_column(Text, default="")
    outcome: Mapped[str] = mapped_column(Text, default="")
    tag: Mapped[str] = mapped_column(String(80), default="")
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    holdout: Mapped[bool] = mapped_column(Boolean, default=True)
    must_have: Mapped[str] = mapped_column(String(240), default="")
    filter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verdict: Mapped[str | None] = mapped_column(String(10), nullable=True)
    auto_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_reply: Mapped[str] = mapped_column(Text, default="")
    updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Pack(Base):
    __tablename__ = "packs"
    id: Mapped[int] = mapped_column(primary_key=True)
    n: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(240), default="")
    body: Mapped[str] = mapped_column(Text, default="[]")
    filter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tool_name: Mapped[str] = mapped_column(String(32), default="")
    files: Mapped[str] = mapped_column(Text, default="")
    live: Mapped[bool] = mapped_column(Boolean, default=False)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Tool(Base):
    __tablename__ = "tools"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(32))
    blurb: Mapped[str] = mapped_column(String(240), default="")
    url: Mapped[str] = mapped_column(String(400), default="")
    method: Mapped[str] = mapped_column(String(8), default="post")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_note: Mapped[str] = mapped_column(Text, default="")
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(120), default="")
    prefix: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20))  # webhook | telegram | email
    secret: Mapped[str] = mapped_column(String(80))
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    text_path: Mapped[str] = mapped_column(String(180), default="message.text")
    reply_url: Mapped[str] = mapped_column(String(400), default="")
    handoff_note: Mapped[str] = mapped_column(String(240), default="I'll get a person on this.")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_poll: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SeenMail(Base):
    __tablename__ = "seen_mail"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"))
    uid: Mapped[str] = mapped_column(String(80))


class CallLog(Base):
    __tablename__ = "calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    source: Mapped[str] = mapped_column(String(80), default="api")
    body: Mapped[str] = mapped_column(Text, default="")
    reply: Mapped[str] = mapped_column(Text, default="")
    action: Mapped[str] = mapped_column(String(20), default="")
    version: Mapped[int] = mapped_column(Integer, default=0)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    mark: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    filter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    pack_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(String(240), default="")
    filter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def init_db():
    Base.metadata.create_all(engine)
    _migrate()
    with SessionLocal() as db:
        if db.get(Setting, "target") is None:
            db.add(Setting(key="target", value="0.9"))
            db.add(Setting(key="public_base", value=""))
            db.commit()


def _migrate():
    # create_all leaves an old sqlite file without the new columns
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    names = set(insp.get_table_names())
    want = {
        "filters": {
            "tool_name": "tool_name VARCHAR(32) DEFAULT ''",
            "tool_on": "tool_on BOOLEAN DEFAULT 0",
            "way": "way VARCHAR(16) DEFAULT ''",
            "instrument": "instrument VARCHAR(32) DEFAULT ''",
        },
        "sources": {
            "filter_id": "filter_id INTEGER",
            "included": "included BOOLEAN DEFAULT 1",
        },
        "rules": {
            "filter_id": "filter_id INTEGER",
            "gate": "gate BOOLEAN DEFAULT 0",
            "words": "words TEXT DEFAULT ''",
        },
        "cases": {"filter_id": "filter_id INTEGER", "source_id": "source_id INTEGER"},
        "packs": {
            "filter_id": "filter_id INTEGER",
            "tool_name": "tool_name VARCHAR(32) DEFAULT ''",
            "files": "files TEXT DEFAULT ''",
        },
        "runs": {"filter_id": "filter_id INTEGER"},
        "calls": {
            "mark": "mark TEXT DEFAULT ''",
            "filter_id": "filter_id INTEGER",
            "detail": "detail TEXT DEFAULT ''",
        },
        "channels": {"last_in": "last_in DATETIME"},
        "tools": {
            "last_at": "last_at DATETIME",
            "last_note": "last_note TEXT DEFAULT ''",
        },
    }
    for table, cols in want.items():
        if table not in names:
            continue
        have = {col["name"] for col in insp.get_columns(table)}
        for col, ddl in cols.items():
            if col in have:
                continue
            try:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))
            except Exception as exc:
                # sqlite sometimes reports the new column twice on startup
                if "duplicate column" not in str(exc).lower():
                    raise


def get_setting(db, key: str, default: str = "") -> str:
    row = db.get(Setting, key)
    return row.value if row else default


def put_setting(db, key: str, value: str):
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value


def secret() -> bytes:
    env = os.environ.get("APP_SECRET")
    if env:
        return env.encode()
    path = DATA / "app_secret"
    if not path.exists():
        path.write_bytes(os.urandom(32))
    return path.read_bytes()


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)
    return salt.hex() + ":" + dk.hex()


def check_password(pw: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split(":")
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)
    return hmac.compare_digest(dk.hex(), dk_hex)


def sign(uid: int, role: str = "owner") -> str:
    role = "reader" if role == "reader" else "owner"
    msg = f"{uid}.{role}.{int(time.time())}"
    sig = hmac.new(secret(), msg.encode(), hashlib.sha256).hexdigest()
    return f"{msg}.{sig}"


def read_session(token: str | None) -> tuple[int, str] | None:
    if not token:
        return None
    parts = token.split(".")
    # older cookies were uid.time.sig and meant the owner
    if len(parts) == 3:
        uid, ts, sig = parts
        role = "owner"
        msg = f"{uid}.{ts}"
    elif len(parts) == 4:
        uid, role, ts, sig = parts
        if role not in {"owner", "reader"}:
            return None
        msg = f"{uid}.{role}.{ts}"
    else:
        return None
    good = hmac.new(secret(), msg.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, sig):
        return None
    try:
        if time.time() - int(ts) > 60 * 60 * 24 * 60:
            return None
        return int(uid), role
    except ValueError:
        return None


def read_sid(token: str | None) -> int | None:
    parsed = read_session(token)
    if parsed is None:
        return None
    return parsed[0]
