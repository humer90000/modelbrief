"""A connected tool answers for real. A correction stays a draft until you publish it."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, init_db
from app.main import app

PROMPTS = []
HITS = []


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


class Hook(BaseHTTPRequestHandler):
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
        HITS.append(self.path)
        if self.path.startswith("/v1"):
            blob = json.dumps(body.get("messages") or [])
            PROMPTS.append(blob)
            if "Tool result" in blob:
                text = '{"action":"reply","text":"Thursday at 16:00."}'
            elif "ASK-OTHER" in blob:
                text = '{"action":"tool","name":"slots","args":{"day":"thursday"}}'
            elif "ASK-CAL" in blob:
                text = '{"action":"tool","name":"calendar","args":{"day":"thursday"}}'
            else:
                text = '{"action":"reply","text":"noted"}'
            self._send({"choices": [{"message": {"content": text}}]})
            return
        self._send({"ok": True, "name": body.get("name")})

    def _send(self, payload):
        out = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def test_real_calls_keep_the_published_lines_while_you_teach():
    PROMPTS.clear()
    HITS.clear()
    client = _client()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        client.post("/api/providers", json={
            "label": "scripted",
            "kind": "openai",
            "base_url": base + "/v1",
            "model": "scripted",
            "api_key": "",
        })
        client.post("/api/connectors/calendar", json={"url": base + "/cal"})
        client.post("/api/tools", json={"name": "slots", "blurb": "other", "url": base + "/slots"})
        clinic = client.post("/api/things", json={"name": "Clinic"}).json()
        bare = client.post("/api/link", json={"filter_id": clinic["id"], "name": "missing"})
        assert bare.status_code == 400
        linked = client.post("/api/link", json={"filter_id": clinic["id"], "name": "calendar"})
        assert linked.status_code == 200, linked.text
        assert linked.json()["on"] is False
        assert client.get(f"/api/link?filter_id={clinic['id']}").json() == {"name": "calendar", "on": False, "way": ""}
        card = next(row for row in client.get("/api/board").json()["things"] if row["name"] == "Clinic")
        assert card["tool"] == ""

        shelf = client.post("/api/sources/paste", json={
            "name": "hatch",
            "text": "The hatch is the blue door.",
            "filter_id": clinic["id"],
            "included": False,
        }).json()
        assert shelf["included"] is False

        client.post("/api/rules", json={
            "body": "The desk opens at 9.",
            "kind": "fact",
            "filter_id": clinic["id"],
        })
        published = client.post("/api/publish", json={"filter_id": clinic["id"]}).json()
        key = client.post("/api/keys", json={"label": "desk"}).json()["token"]
        headers = {"Authorization": "Bearer " + key}

        other = client.post("/v1/handle", headers=headers, json={"text": "ASK-OTHER thursday", "filter": "Clinic"})
        assert other.status_code == 200, other.text
        assert other.json()["steps"][0]["ok"] is True
        assert HITS.count("/slots") == 1
        quiet = client.post("/v1/handle", headers=headers, json={"text": "Where is the hatch?", "filter": "Clinic"})
        assert all(row["name"] != "hatch" for row in quiet.json()["sources"])

        used = client.post(f"/api/sources/{shelf['id']}/include", json={"on": True})
        assert used.status_code == 200, used.text
        still = client.post("/v1/handle", headers=headers, json={"text": "Where is the hatch?", "filter": "Clinic"})
        assert all(row["name"] != "hatch" for row in still.json()["sources"])
        client.post("/api/publish", json={"filter_id": clinic["id"]})
        seen = client.post("/v1/handle", headers=headers, json={"text": "Where is the hatch?", "filter": "Clinic"})
        assert any(row["name"] == "hatch" for row in seen.json()["sources"])

        client.post("/api/way", json={"filter_id": clinic["id"], "way": "beside"})
        turned = client.post("/api/link", json={"filter_id": clinic["id"], "name": "calendar", "on": True})
        assert turned.json()["on"] is True
        client.post("/api/publish", json={"filter_id": clinic["id"]})
        before = HITS.count("/slots")
        blocked = client.post("/v1/handle", headers=headers, json={"text": "ASK-OTHER thursday", "filter": "Clinic"})
        assert blocked.json()["steps"][0]["ok"] is False
        assert "not on this one" in blocked.json()["steps"][0]["detail"]
        assert HITS.count("/slots") == before

        cal = client.post("/v1/handle", headers=headers, json={"text": "ASK-CAL thursday", "filter": "Clinic"})
        assert cal.status_code == 200, cal.text
        assert cal.json()["steps"][0]["ok"] is True
        assert cal.json()["text"] == "Thursday at 16:00."
        cal_hits = HITS.count("/cal")
        practice = client.post("/api/try", json={"text": "ASK-CAL thursday", "filter_id": clinic["id"]})
        assert practice.status_code == 200, practice.text
        assert "practice" in practice.json()["steps"][0]["detail"]
        assert HITS.count("/cal") == cal_hits

        call_id = client.get(f"/api/learn?filter_id={clinic['id']}").json()["calls"][0]["id"]
        taught = client.post(f"/api/calls/{call_id}/learn", json={"line": "We open at 9."})
        assert taught.status_code == 200, taught.text
        assert taught.json()["draft"] is True
        extra = client.post("/api/rules", json={
            "body": "Leave this one off.",
            "kind": "fact",
            "filter_id": clinic["id"],
        }).json()
        client.patch(f"/api/rules/{extra['id']}", json={"status": "draft"})
        drafts = client.get(f"/api/rules?filter_id={clinic['id']}").json()
        learned = next(row for row in drafts if row["body"] == "We open at 9.")
        assert learned["status"] == "draft"
        client.patch(f"/api/rules/{learned['id']}", json={"status": "live"})
        left = client.get(f"/api/rules?filter_id={clinic['id']}").json()
        assert any(row["body"] == "Leave this one off." and row["status"] == "draft" for row in left)
        held = client.post("/v1/handle", headers=headers, json={"text": "hello there", "filter": "Clinic"})
        assert "We open at 9." not in PROMPTS[-1]
        assert held.json()["version"] != 0
        nxt = client.post("/api/publish", json={"filter_id": clinic["id"]}).json()
        assert nxt["version"] != published["version"]
        client.post("/v1/handle", headers=headers, json={"text": "hello there", "filter": "Clinic"})
        assert "We open at 9." in PROMPTS[-1]
        assert "Leave this one off." not in PROMPTS[-1]
    finally:
        httpd.shutdown()
        _close(client)


def test_customers_keep_the_last_release_until_you_send_the_next():
    PROMPTS.clear()
    HITS.clear()
    client = _client()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        client.post("/api/providers", json={
            "label": "scripted",
            "kind": "openai",
            "base_url": base + "/v1",
            "model": "scripted",
            "api_key": "",
        })
        client.post("/api/connectors/calendar", json={"url": base + "/cal"})
        clinic = client.post("/api/things", json={"name": "Clinic"}).json()
        bare = client.post("/api/rules", json={"body": "We open at 9.", "kind": "fact", "filter_id": clinic["id"]})
        # the provider above is already connected, so this line can go out
        first = client.post("/api/publish", json={"filter_id": clinic["id"]})
        assert first.status_code == 200, first.text
        key = client.post("/api/keys", json={"label": "desk"}).json()["token"]
        headers = {"Authorization": "Bearer " + key}
        client.post("/v1/handle", headers=headers, json={"text": "hello there", "filter": "Clinic"})
        assert "We open at 9." in PROMPTS[-1]
        client.post("/api/rules", json={"body": "Ask for a name.", "kind": "fact", "filter_id": clinic["id"]})
        client.post("/v1/handle", headers=headers, json={"text": "hello there", "filter": "Clinic"})
        assert "Ask for a name." not in PROMPTS[-1]
        shipped = client.post("/api/publish", json={"filter_id": clinic["id"]})
        assert shipped.status_code == 200, shipped.text
        assert shipped.json()["version"] != first.json()["version"]
        client.post("/v1/handle", headers=headers, json={"text": "hello there", "filter": "Clinic"})
        assert "Ask for a name." in PROMPTS[-1]
        back = client.post("/api/restore", json={"filter_id": clinic["id"]})
        assert back.status_code == 200, back.text
        assert back.json()["version"] == first.json()["version"]
        client.post("/v1/handle", headers=headers, json={"text": "hello there", "filter": "Clinic"})
        assert "Ask for a name." not in PROMPTS[-1]
        assert "We open at 9." in PROMPTS[-1]
        client.post("/api/rules", json={"body": "We close at 6.", "kind": "hours", "filter_id": clinic["id"]})
        client.post("/api/rules", json={"body": "We close at 8.", "kind": "hours", "filter_id": clinic["id"]})
        clash = client.post("/api/publish", json={"filter_id": clinic["id"]})
        assert clash.status_code == 400
        assert "disagree" in clash.text
        copy = client.get("/api/backup").json()
        assert copy["kind"] == "trainer-desk"
        assert any(row["body"] == "We open at 9." for row in copy["rules"])
        client.post("/api/reader", json={"password": "front desk"})
        client.post("/api/logout")
        reader = client.post("/api/login", json={"password": "front desk"})
        assert reader.json()["role"] == "reader"
        assert client.get("/api/inbox").status_code == 200
        assert client.post("/api/publish", json={"filter_id": clinic["id"]}).status_code == 403
        assert bare.status_code == 200
    finally:
        httpd.shutdown()
        _close(client)
