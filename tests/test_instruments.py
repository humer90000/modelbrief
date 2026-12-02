"""Teaching an instrument the owner already has does not connect it."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, init_db
from app.main import app


def _wipe():
    init_db()
    db = SessionLocal()
    try:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    finally:
        db.close()


def _client():
    _wipe()
    client = TestClient(app)
    client.__enter__()
    res = client.post("/api/setup", json={"password": "correct horse"})
    assert res.status_code == 200, res.text
    return client


def _close(client):
    client.__exit__(None, None, None)
    _wipe()


def test_teach_writes_drafts_and_leaves_the_tool_alone():
    c = _client()
    try:
        rows = c.get("/api/instruments").json()
        ids = [row["id"] for row in rows]
        assert "site" in ids and "reviews" in ids and "phone" in ids
        assert c.post("/api/instruments/nope/teach").status_code == 404

        first = c.post("/api/instruments/phone/teach")
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["title"] == "Inbound calls"
        assert body["added_rules"] == 4 and body["added_cases"] == 3
        assert c.get("/api/channels").json() == []
        second = c.post("/api/instruments/phone/teach").json()
        assert second["added_rules"] == 0 and second["added_cases"] == 0

        reviews = c.post("/api/instruments/reviews/teach").json()
        assert reviews["added_rules"] == 4
        kinds = {row["kind"] for row in c.get("/api/rules").json()}
        assert "tone" in kinds and "handoff" in kinds
        assert all(row["status"] == "draft" for row in c.get("/api/rules").json())
    finally:
        _close(c)


def test_stop_lines_fire_in_practice_while_still_off():
    c = _client()
    try:
        cafe = c.post("/api/things", json={"name": "Oven", "instrument": "cafe"}).json()
        nuts = c.post("/api/try", json={"text": "Does the soup have nuts?", "filter_id": cafe["id"]})
        assert nuts.status_code == 200, nuts.text
        assert nuts.json()["reason"] == "gate"
        assert "person" in nuts.json()["text"].lower()
    finally:
        _close(c)


def test_a_voice_assistant_a_shop_and_the_new_ones_stay_drafts():
    c = _client()
    try:
        ids = [row["id"] for row in c.get("/api/instruments").json()]
        for name in ("assistant", "delivery", "classes", "cafe", "trade"):
            assert name in ids
        voice = c.post("/api/instruments/assistant/teach")
        assert voice.status_code == 200, voice.text
        assert voice.json()["title"] == "Voice assistant"
        assert voice.json()["added_rules"] == 5
        assert voice.json()["added_cases"] == 3
        assert c.get("/api/channels").json() == []
        gate = next(row for row in c.get("/api/rules").json() if row["gate"])
        assert "card" in gate["words"]
        assert "lawyer" in gate["words"]
        again = c.post("/api/instruments/assistant/teach").json()
        assert again["added_rules"] == 0 and again["added_cases"] == 0

        shop = c.post("/api/things", json={"name": "Counter", "instrument": "shop"}).json()
        assert shop["created"] is True
        assert shop["instrument"] == "shop"
        assert shop["added_rules"] == 8
        on_shop = c.get(f"/api/rules?filter_id={shop['id']}").json()
        assert any("in stock" in row["body"] for row in on_shop)
        assert any(row["gate"] and "checkout" in row["words"] for row in on_shop)
        assert all(row["filter_id"] != shop["id"] for row in c.get("/api/rules?main=1").json())

        dropped = c.post("/api/instruments/delivery/teach?filter_id=%s" % shop["id"]).json()
        assert dropped["title"] == "Local delivery"
        card = next(row for row in c.get("/api/board").json()["things"] if row["id"] == shop["id"])
        assert card["instrument"] == "shop"
        assert dropped["added_rules"] == 4
        assert c.get("/api/channels").json() == []
        studio = c.post("/api/instruments/classes/teach").json()
        assert studio["added_rules"] == 4
        cafe = c.post("/api/instruments/cafe/teach").json()
        assert cafe["added_rules"] == 4
        assert any(row["gate"] and "allergy" in row["words"] for row in c.get("/api/rules?main=1").json())
    finally:
        _close(c)


class _Shop(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) or b"{}"
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {}
        blob = json.dumps(body.get("messages") or [])
        if "PO boxes" in blob:
            text = '{"action":"reply","text":"We do not ship to PO boxes."}'
        else:
            text = '{"action":"reply","text":"noted"}'
        out = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def test_a_shop_you_use_answers_and_callers_get_that_version():
    c = _client()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Shop)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        c.post("/api/instruments/assistant/teach")
        shop = c.post("/api/things", json={"name": "Counter", "instrument": "shop"}).json()
        early = c.post("/api/try", json={"text": "Can I get a refund?", "filter_id": shop["id"]})
        assert early.status_code == 200, early.text
        assert early.json()["reason"] == "gate"
        used = c.post("/api/use", json={"filter_id": shop["id"]})
        assert used.status_code == 200, used.text
        assert used.json()["turned"] == 8
        assert c.post("/api/use", json={"filter_id": shop["id"]}).json()["turned"] == 0
        assert all(row["status"] == "draft" for row in c.get("/api/rules?main=1").json())
        assert c.post("/api/use", json={"filter_id": 99999}).status_code == 404

        gated = c.post("/api/try", json={"text": "Can I get a refund?", "filter_id": shop["id"]})
        assert gated.status_code == 200, gated.text
        assert gated.json()["reason"] == "gate"
        assert "person" in gated.json()["text"].lower()
        assert c.post("/api/try", json={"text": "Can I get a refund?"}).status_code == 400

        made = c.post("/api/providers", json={
            "label": "scripted",
            "kind": "openai",
            "base_url": base + "/v1",
            "model": "scripted",
            "api_key": "",
        })
        assert made.status_code == 200, made.text
        bare = c.post("/api/try", json={"text": "give me your photo"})
        assert bare.status_code == 200, bare.text
        assert bare.json()["text"]
        asked = c.post("/api/try", json={"text": "Do you ship to a PO box?", "filter_id": shop["id"]})
        assert asked.status_code == 200, asked.text
        assert "PO boxes" in asked.json()["text"]

        published = c.post("/api/publish", json={"note": "counter", "filter_id": shop["id"]})
        assert published.status_code == 200, published.text
        version = published.json()["version"]
        key = c.post("/api/keys", json={"label": "counter"}).json()["token"]
        headers = {"Authorization": "Bearer " + key}
        live = c.post("/v1/handle", headers=headers, json={"text": "refund this coat", "filter": "Counter"})
        assert live.status_code == 200, live.text
        assert live.json()["reason"] == "gate"
        assert live.json()["version"] == version
        other = c.post("/v1/handle", headers=headers, json={"text": "Do you ship to a PO box?", "filter": "Counter"})
        assert "PO boxes" in other.json()["text"]
        assert other.json()["version"] == version
        missed = c.post("/v1/handle", headers=headers, json={"text": "refund this coat"})
        assert missed.json()["reason"] == "nothing published yet"
    finally:
        httpd.shutdown()
        _close(c)
