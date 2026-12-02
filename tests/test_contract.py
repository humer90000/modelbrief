"""The desk owes the owner a score and a frozen pack. A scripted model makes the product the thing under test."""

import json
import socket
import threading
import time
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, init_db
from app.ingest import extract
from app.mailer import poll_due
from app.main import app


class Tape:
    lock = threading.Lock()
    hits = []
    reject_temp = False
    mode = "json"


def _reset(mode="json", reject_temp=False):
    with Tape.lock:
        Tape.hits.clear()
        Tape.mode = mode
        Tape.reject_temp = reject_temp


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            body = {}
        with Tape.lock:
            Tape.hits.append({"path": self.path, "body": body})
            mode = Tape.mode
            reject = Tape.reject_temp
        if self.path.endswith("/embeddings"):
            if mode == "embed_fail":
                self._send(500, {"error": "no embeddings"})
                return
            rows = [{"index": i, "embedding": [float(i + 1), 0.0]} for i in range(len(body.get("input") or []))]
            rows.reverse()
            self._send(200, {"data": rows})
            return
        if self.path.endswith("/messages"):
            self._send(200, {"content": [{"type": "text", "text": "pong"}]})
            return
        if self.path.endswith("/reply"):
            self._send(200, {"ok": True})
            return
        if reject and "temperature" in body:
            self._send(400, {"error": "temperature is not supported for Bearer super-secret-key-99"})
            return
        if mode == "odd":
            self._send(200, {"choices": []})
            return
        if mode == "error":
            self._send(500, {"error": "Bearer super-secret-key-99 blew up"})
            return
        messages = body.get("messages") or []
        system = " ".join(m.get("content") or "" for m in messages if m.get("role") == "system")
        user = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user = msg.get("content") or ""
                break
        if "JSON array" in system:
            text = '[{"kind":"fact","body":"Store hours are 9 to 18 on weekdays."}]'
        elif "single word pong" in user.lower():
            text = "pong"
        elif "PASS30" in user:
            text = '{"action":"reply","text":"Returns are accepted within 30 days."}'
        elif "HAND" in user:
            text = '{"action":"handoff","text":""}'
        else:
            text = '{"action":"reply","text":"noted"}'
        self._send(200, {"choices": [{"message": {"content": text}}]})

    def _send(self, code, payload):
        raw = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def _prompts():
    with Tape.lock:
        blobs = []
        for hit in Tape.hits:
            if not str(hit["path"]).endswith("/chat/completions"):
                continue
            msgs = hit["body"].get("messages") or []
            blobs.append("\n".join(m.get("content") or "" for m in msgs))
        return blobs


def _wipe():
    init_db()
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()


@pytest.fixture(scope="session")
def box():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    httpd.base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield httpd
    httpd.shutdown()


@pytest.fixture()
def client():
    _wipe()
    with TestClient(app) as c:
        res = c.post("/api/setup", json={"password": "correct horse"})
        assert res.status_code == 200, res.text
        yield c
    _wipe()


def _model(c, box, **extra):
    body = {
        "label": "scripted",
        "kind": "openai",
        "base_url": box.base + "/v1",
        "model": "scripted",
        "embed_model": "",
        "api_key": "",
    }
    body.update(extra)
    res = c.post("/api/providers", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def test_hidden_case_is_not_taught_and_callers_keep_the_old_pack(client, box):
    c = client
    _model(c, box)
    c.post("/api/rules", json={"body": "OLD-RULE-TOKEN is the policy.", "kind": "fact"})
    shelved = c.post("/api/rules", json={"body": "SHELVE-TOKEN is retired.", "kind": "limit"}).json()
    assert c.patch(f"/api/rules/{shelved['id']}", json={"status": "shelved"}).status_code == 200
    c.post("/api/cases", json={
        "situation": "refund the coat please",
        "outcome": "UNIQUE-HOLDOUT-TOKEN a person handles it",
        "holdout": True,
    })
    c.post("/api/cases", json={
        "situation": "refund the coat",
        "outcome": "TEACH-TOKEN within 30 days",
        "holdout": False,
    })
    c.post("/api/sources/paste", json={
        "name": "note",
        "text": "refund coat XYLOPHONE-NOTE is in the file",
    })
    assert c.post("/api/publish", json={"note": "v1"}).json()["version"] == 1
    live = next(r for r in c.get("/api/rules").json() if "OLD-RULE-TOKEN" in r["body"])
    quoted = c.post("/api/rules", json={"body": 'Say "hello" and don\'t break.', "kind": "fact"}).json()
    assert c.patch(f"/api/rules/{live['id']}", json={"body": "NEW-RULE-TOKEN is the policy."}).status_code == 200
    assert c.get("/api/learn").json()["since_publish"] is True

    _reset()
    key = c.post("/api/keys", json={"label": "shop"}).json()["token"]
    handled = c.post(
        "/v1/handle",
        headers={"Authorization": f"Bearer {key}"},
        json={"text": "refund the coat please", "meta": {"from": "shop-till"}},
    )
    assert handled.status_code == 200, handled.text
    assert handled.json()["version"] == 1
    assert handled.json()["action"] == "reply"
    blob = _prompts()[-1]
    assert "OLD-RULE-TOKEN" in blob
    assert "NEW-RULE-TOKEN" not in blob
    assert "SHELVE-TOKEN" not in blob
    assert "UNIQUE-HOLDOUT-TOKEN" not in blob
    assert "TEACH-TOKEN" in blob
    assert "XYLOPHONE-NOTE" in blob
    assert 'Say "hello"' not in blob
    calls = c.get("/api/learn").json()["calls"]
    assert calls[0]["source"] == "shop-till"

    _reset()
    case_id = next(row["id"] for row in c.get("/api/cases").json() if row["holdout"])
    tried = c.post(f"/api/cases/{case_id}/try")
    assert tried.status_code == 200, tried.text
    blob = _prompts()[-1]
    assert "NEW-RULE-TOKEN" in blob
    assert "OLD-RULE-TOKEN" not in blob
    assert "UNIQUE-HOLDOUT-TOKEN" not in blob
    assert quoted["id"]

    again = c.post("/api/publish", json={"note": "v2"})
    assert again.json()["version"] == 2
    assert c.get("/api/learn").json()["since_publish"] is False
    _reset()
    handled = c.post(
        "/v1/handle",
        headers={"Authorization": f"Bearer {key}"},
        json={"text": "refund the coat please"},
    )
    assert handled.json()["version"] == 2
    assert "NEW-RULE-TOKEN" in _prompts()[-1]
    assert "SHELVE-TOKEN" not in _prompts()[-1]


def test_unrun_case_counts_and_a_bad_mark_sticks_until_the_next_check(client, box):
    c = client
    _model(c, box)
    c.post("/api/rules", json={"body": "Returns are accepted within 30 days.", "kind": "fact"})
    first = c.post("/api/cases", json={
        "situation": "PASS30 coat from last week",
        "outcome": "Returns are accepted within 30 days.",
        "tag": "returns",
        "holdout": True,
        "must_have": "30",
    }).json()
    learn = c.get("/api/learn").json()
    assert learn["passed"] == 0 and learn["total"] == 1
    assert "have been run" in learn["verdict"]

    drill = c.post("/api/drill")
    assert drill.status_code == 200, drill.text
    assert drill.json()["passed"] == 1 and drill.json()["total"] == 1

    second = c.post("/api/cases", json={
        "situation": "something else entirely",
        "outcome": "A person has to approve refunds over 50.",
        "tag": "refunds",
        "holdout": True,
    }).json()
    learn = c.get("/api/learn").json()
    assert (learn["passed"], learn["total"]) == (1, 2)
    assert any(w["tag"] == "refunds" and w["passed"] == 0 for w in learn["weak"])

    assert c.patch(f"/api/cases/{first['id']}", json={"verdict": "bad"}).status_code == 200
    assert c.get("/api/learn").json()["passed"] == 0
    assert c.patch(f"/api/cases/{first['id']}", json={"verdict": "sideways"}).status_code == 400

    drill = c.post("/api/drill")
    assert drill.json()["passed"] == 1 and drill.json()["total"] == 2
    rows = {row["id"]: row for row in c.get("/api/cases").json()}
    assert rows[first["id"]]["verdict"] is None
    assert rows[first["id"]]["auto_ok"] is True
    assert rows[second["id"]]["auto_ok"] is False


def test_check_stops_at_forty(client, box):
    c = client
    _model(c, box)
    c.post("/api/rules", json={"body": "Returns are accepted within 30 days.", "kind": "fact"})
    for i in range(40):
        res = c.post("/api/cases", json={
            "situation": f"ordinary case {i}",
            "outcome": "Returns are accepted within 30 days.",
            "holdout": True,
        })
        assert res.status_code == 200
    res = c.post("/api/cases", json={
        "situation": "FORTY the one past the cap",
        "outcome": "Returns are accepted within 30 days.",
        "holdout": True,
    })
    assert res.status_code == 200
    _reset()
    drill = c.post("/api/drill")
    assert drill.status_code == 200, drill.text
    learn = drill.json()
    assert learn["passed"] == 0 and learn["total"] == 41
    assert learn["runs"][0]["passed"] == 0
    assert learn["runs"][0]["total"] == 40
    assert learn["runs"][0]["note"] == "stopped at 40 cases"
    assert all("FORTY" not in blob for blob in _prompts())


def test_three_flat_checks_are_called_stalled(client, box):
    c = client
    _model(c, box)
    c.post("/api/rules", json={"body": "Refunds over 50 need a person.", "kind": "handoff"})
    c.post("/api/cases", json={
        "situation": "refund me please",
        "outcome": "A person has to approve refunds over 50.",
        "tag": "refunds",
        "holdout": True,
    })
    for _ in range(3):
        assert c.post("/api/drill").status_code == 200
    learn = c.get("/api/learn").json()
    assert learn["stalled"] is True
    assert "barely moved" in learn["verdict"]


def test_dead_model_hands_off_without_leaking_the_key(client, box):
    c = client
    row = _model(c, box, api_key="super-secret-key-99")
    c.post("/api/rules", json={"body": "Returns are accepted within 30 days.", "kind": "fact"})
    c.post("/api/publish", json={"note": "v1"})
    key = c.post("/api/keys", json={"label": "shop"}).json()["token"]

    _reset("error")
    ping = c.post(f"/api/providers/{row['id']}/ping")
    assert ping.status_code == 200
    assert ping.json()["ok"] is False
    assert "super-secret-key-99" not in ping.json()["detail"]

    _reset("odd")
    handled = c.post("/v1/handle", headers={"Authorization": f"Bearer {key}"}, json={"text": "hi"})
    assert handled.status_code == 200
    assert handled.json()["action"] == "handoff"
    assert handled.json()["reason"] == "model"
    assert "odd response" in handled.json()["text"]

    _reset(reject_temp=True)
    ping = c.post(f"/api/providers/{row['id']}/ping")
    assert ping.json()["ok"] is True
    with Tape.lock:
        temps = ["temperature" in hit["body"] for hit in Tape.hits if str(hit["path"]).endswith("/chat/completions")]
    assert temps == [True, False]

    listed = c.get("/api/providers").json()
    assert listed[0]["key_hint"].endswith("y-99") or listed[0]["key_hint"].endswith("-99")
    assert "super-secret-key-99" not in json.dumps(listed)

    other = _model(c, box, model="second-model", label="other")
    assert other["in_use"] is False
    assert c.post(f"/api/providers/{other['id']}/use").json()["in_use"] is True
    _reset()
    c.post("/v1/handle", headers={"Authorization": f"Bearer {key}"}, json={"text": "hi"})
    with Tape.lock:
        assert Tape.hits[-1]["body"]["model"] == "second-model"

    anthro = c.post("/api/providers", json={
        "label": "claude",
        "kind": "anthropic",
        "base_url": box.base,
        "model": "claude-test",
        "api_key": "sk-ant-testkey123",
    })
    assert anthro.status_code == 200
    ping = c.post(f"/api/providers/{anthro.json()['id']}/ping")
    assert ping.json() == {"ok": True, "detail": "pong"}


def test_channels_pause_nested_text_and_the_reply_url(client, box):
    c = client
    _model(c, box)
    c.post("/api/rules", json={"body": "Refunds over 50 need a person.", "kind": "handoff"})
    c.post("/api/publish", json={"note": "v1"})
    made = c.post("/api/channels", json={
        "name": "meta",
        "kind": "webhook",
        "text_path": "entry.0.messaging.0.message.text",
        "reply_url": box.base + "/reply",
        "handoff_note": "NOTE-TO-PERSON",
        "config": {},
    })
    assert made.status_code == 200, made.text
    hook = made.json()["hook_url"]
    payload = {"entry": [{"messaging": [{"message": {"text": "HAND this refund"}}]}]}
    _reset()
    got = c.post(hook, json=payload)
    assert got.status_code == 200, got.text
    assert got.json()["action"] == "handoff"
    assert got.json()["text"] == ""
    with Tape.lock:
        replies = [hit for hit in Tape.hits if hit["path"].endswith("/reply")]
    assert replies and replies[0]["body"]["text"] == "NOTE-TO-PERSON"
    assert replies[0]["body"]["version"] == 1

    assert c.patch(f"/api/channels/{made.json()['id']}", json={"enabled": False}).status_code == 200
    assert c.post(hook, json=payload).status_code == 404
    assert c.post(hook + "nope", json=payload).status_code == 404
    assert c.post(hook, content=b"not-json", headers={"Content-Type": "application/json"}).status_code in (400, 404)

    mail = c.post("/api/channels", json={
        "name": "inbox",
        "kind": "email",
        "text_path": "",
        "config": {"host": "127.0.0.1", "user": "ada", "password": "super-secret-mail", "port": 1993},
    })
    assert mail.status_code == 200
    masked = mail.json()["config"]["password"]
    assert "super-secret-mail" not in masked
    assert masked.endswith("mail") or masked == "•••"


def test_auth_and_the_key_are_not_decorative(client):
    c = client
    assert c.post("/api/setup", json={"password": "correct horse"}).status_code == 400
    bare = TestClient(app)
    assert bare.get("/api/rules").status_code == 401
    assert bare.post("/api/login", json={"password": "nope-nope"}).status_code == 401
    forged = TestClient(app)
    forged.cookies.set("sid", "1.1.not-a-real-signature")
    assert forged.get("/api/rules").status_code == 401
    assert c.get("/api/rules").status_code == 200

    made = c.post("/api/keys", json={"label": "shop"}).json()
    listed = c.get("/api/keys").json()
    assert "token" not in listed[0]
    assert listed[0]["prefix"] == made["token"][:8]
    assert c.post("/v1/handle", headers={"Authorization": "Bearer " + made["token"]}, json={"text": "hi"}).json()["reason"] == "nothing published yet"
    assert c.delete(f"/api/keys/{made['id']}").status_code == 200
    assert c.post("/v1/handle", headers={"Authorization": "Bearer " + made["token"]}, json={"text": "hi"}).status_code == 401

    c.post("/api/logout")
    assert c.get("/api/rules").status_code == 401


def test_files_boundaries_and_saved_mail(client, box):
    c = client
    _model(c, box, embed_model="embed-test")
    _reset("embed_fail")
    html = c.post(
        "/api/sources/file",
        files={"file": ("note.html", b"<html><script>steal()</script><p>Blue ticket means a manager.</p></html>", "text/html")},
    )
    assert html.status_code == 200, html.text
    assert html.json()["chars"] < 80
    assert "steal" not in str(html.json())

    msg = EmailMessage()
    msg["From"] = "ada@shop.test"
    msg["Subject"] = "coats"
    msg.set_content("<p>Gift cards are not refundable.</p><script>steal()</script>", subtype="html")
    saved = extract("note.eml", msg.as_bytes())
    assert "Gift cards are not refundable" in saved
    assert "steal" not in saved
    uploaded = c.post("/api/sources/file", files={"file": ("note.eml", msg.as_bytes(), "message/rfc822")})
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["chars"] > 20

    bad = c.post("/api/sources/file", files={"file": ("x.pdf", b"%PDF-1.4 not a pdf", "application/pdf")})
    assert bad.status_code == 400

    sneaky = c.post(
        "/api/sources/file",
        files={"file": ("..\\..\\win.ini", b"hello from the upload", "text/plain")},
    )
    assert sneaky.status_code == 200
    assert sneaky.json()["name"] == "win.ini"

    assert c.post("/api/sources/paste", json={"name": "x", "text": "   "}).status_code == 400
    huge = c.post("/api/sources/paste", json={"name": "big", "text": "A" * 180_001})
    assert huge.status_code == 200
    assert huge.json()["chars"] == 180_000

    over = c.post(
        "/api/sources/file",
        files={"file": ("big.txt", b"x" * (15 * 1024 * 1024 + 1), "text/plain")},
    )
    assert over.status_code == 413

    short = c.post("/api/rules", json={"body": "Long enough.", "kind": "nope"})
    assert short.json()["kind"] == "fact"
    assert c.patch(f"/api/rules/{short.json()['id']}", json={"body": "no"}).status_code == 400
    assert c.get("/api/rules").json()[0]["body"] == "Long enough."

    memo = c.post("/api/sources/paste", json={"name": "memo", "text": "just a memo about coats"}).json()
    _reset()
    drafted = c.post("/api/rules/suggest", json={"source_id": memo["id"]})
    assert drafted.status_code == 200, drafted.text
    assert drafted.json()["added"] == 1 and drafted.json()["parsed"] is True
    draft = next(r for r in c.get("/api/rules").json() if r["status"] == "draft")
    assert draft["body"].startswith("Store hours")
    again = c.post("/api/rules/suggest", json={"source_id": memo["id"]})
    assert again.json()["added"] == 0 and again.json()["parsed"] is True
    c.post("/api/rules", json={"body": "Returns are accepted within 30 days.", "kind": "fact"})
    c.post("/api/publish", json={})
    _reset()
    key = c.post("/api/keys", json={"label": "shop"}).json()["token"]
    c.post("/v1/handle", headers={"Authorization": f"Bearer {key}"}, json={"text": "what are store hours"})
    assert "Store hours are 9 to 18" not in _prompts()[-1]


def test_suggest_returns_400_when_model_unreachable(client):
    c = client
    gone = c.post(
        "/api/providers",
        json={
            "label": "dead",
            "kind": "openai",
            "base_url": "http://127.0.0.1:9/v1",
            "model": "x",
            "embed_model": "",
            "api_key": "",
        },
    )
    assert gone.status_code == 200 and gone.json()["in_use"] is True
    memo = c.post("/api/sources/paste", json={"name": "memo", "text": "We close at 6 on weekdays."}).json()
    bad = c.post("/api/rules/suggest", json={"source_id": memo["id"]})
    assert bad.status_code == 400
    assert bad.json()["detail"]


def test_hanging_mailbox_does_not_block_a_save(client):
    box = {"ready": threading.Event(), "held": threading.Event(), "release": threading.Event()}

    def listen():
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        box["port"] = sock.getsockname()[1]
        box["ready"].set()
        conn, _ = sock.accept()
        box["held"].set()
        box["release"].wait(20)
        conn.close()
        sock.close()

    threading.Thread(target=listen, daemon=True).start()
    assert box["ready"].wait(2)
    made = client.post("/api/channels", json={
        "name": "hung",
        "kind": "email",
        "text_path": "",
        "config": {"host": "127.0.0.1", "port": box["port"], "user": "ada", "password": "x"},
    })
    assert made.status_code == 200, made.text

    def poll():
        db = SessionLocal()
        try:
            poll_due(db)
        finally:
            db.close()

    threading.Thread(target=poll, daemon=True).start()
    assert box["held"].wait(5)
    started = time.time()
    saved = client.post("/api/rules", json={"body": "Saved while the mailbox hung.", "kind": "fact"})
    elapsed = time.time() - started
    box["release"].set()
    assert saved.status_code == 200, saved.text
    assert elapsed < 2, elapsed


def test_saved_html_mail_unit():
    msg = EmailMessage()
    msg["From"] = "ada@shop.test"
    msg["Subject"] = "coats"
    msg.set_content("<html><body><p>Blue ticket means a manager.</p><script>nope()</script></body></html>", subtype="html")
    text = extract("x.eml", msg.as_bytes())
    assert "Blue ticket means a manager" in text
    assert "nope" not in text
