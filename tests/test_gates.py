"""A gate stops the model. A named filter does not leak into the main pile."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient

from app.chats import parse_chat, read_chat
from app.db import Base, SessionLocal, init_db
from app.gates import phrase_in
from app.main import app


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


class Script(BaseHTTPRequestHandler):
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
        blob = json.dumps(body.get("messages") or [])
        if "NEW-DOOR" in blob:
            text = '{"action":"reply","text":"Parcels use the side door."}'
        elif "OLD-DOOR" in blob:
            text = '{"action":"reply","text":"The side door is for parcels."}'
        elif "OPEN-LATE" in blob:
            text = '{"action":"reply","text":"We are open 9 to 18."}'
        else:
            text = '{"action":"reply","text":"noted"}'
        raw_out = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw_out)))
        self.end_headers()
        self.wfile.write(raw_out)


def _server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Script)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _model(client, base):
    res = client.post("/api/providers", json={
        "label": "scripted",
        "kind": "openai",
        "base_url": base + "/v1",
        "model": "scripted",
        "api_key": "",
    })
    assert res.status_code == 200, res.text


def test_a_word_inside_another_word_does_not_trip():
    assert phrase_in("tooth", "my tooth hurts")
    assert not phrase_in("tooth", "toothache since Monday")
    assert phrase_in("money back", "I want my money back")
    assert not phrase_in("pay", "paypal receipt")


def test_gate_answers_before_the_model_and_names_the_rule():
    client = _client()
    httpd, base = _server()
    try:
        _model(client, base)
        made = client.post("/api/rules", json={
            "body": "A person takes tooth questions.",
            "kind": "handoff",
            "gate": True,
            "words": "tooth, teeth",
        })
        assert made.json()["gate"] is True
        client.post("/api/rules", json={"body": "We are open 9 to 18 on weekdays.", "kind": "hours"})
        assert client.post("/api/publish", json={"note": "v1"}).json()["version"] == 1
        key = client.post("/api/keys", json={"label": "desk"}).json()["token"]
        HITS.clear()
        gated = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + key},
            json={"text": "my tooth hurts"},
        )
        assert gated.status_code == 200, gated.text
        body = gated.json()
        assert body["reason"] == "gate"
        assert body["action"] == "handoff"
        assert "person" in body["text"]
        assert body["rule"]["kind"] == "handoff"
        assert HITS == []
        mark = client.get("/api/learn").json()["calls"][0]["mark"]
        assert mark.startswith("handoff:")

        HITS.clear()
        client.patch(f"/api/rules/{made.json()['id']}", json={"words": "pay"})
        client.post("/api/publish", json={"note": "v2"})
        slipped = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + key},
            json={"text": "paypal receipt OPEN-LATE"},
        )
        assert slipped.json()["reason"] != "gate"
        assert slipped.json()["action"] == "reply"
        assert slipped.json()["rule"]["kind"] == "hours"
        assert HITS
    finally:
        httpd.shutdown()
        _close(client)


def test_a_named_filter_keeps_its_own_published_pack():
    client = _client()
    httpd, base = _server()
    try:
        _model(client, base)
        client.post("/api/rules", json={"body": "Main door rule stays.", "kind": "fact"})
        assert client.post("/api/publish", json={"note": "main"}).json()["version"] == 1
        clinic = client.post("/api/filters", json={"name": "Clinic"}).json()
        assert client.post("/api/filters", json={"name": "clinic"}).status_code == 400
        assert client.post("/api/filters", json={"name": "Main"}).status_code == 400
        client.post("/api/rules", json={
            "body": "Clinic only line here.",
            "kind": "fact",
            "filter_id": clinic["id"],
        })
        published = client.post("/api/publish", json={"note": "clinic", "filter_id": clinic["id"]})
        assert published.json()["version"] == 2
        key = client.post("/api/keys", json={"label": "desk"}).json()["token"]
        main = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + key},
            json={"text": "hello"},
        )
        named = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + key},
            json={"text": "hello", "filter": "clinic"},
        )
        missing = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + key},
            json={"text": "hello", "filter": "Nope"},
        )
        assert main.json()["version"] == 1
        assert named.json()["version"] == 2
        assert missing.json()["reason"] == "no such filter"
        taught = client.post(f"/api/instruments/shop/teach?filter_id={clinic['id']}")
        assert taught.json()["added_rules"] == 8
        on_clinic = client.get(f"/api/rules?filter_id={clinic['id']}").json()
        assert any(row["gate"] and "refund" in row["words"] for row in on_clinic)
        assert client.get("/api/rules?main=1").json()
        assert all(row["filter_id"] != clinic["id"] for row in client.get("/api/rules?main=1").json())
        note = client.post("/api/sources/paste", json={
            "name": "clinic notes",
            "text": "We close on Sunday.",
            "filter_id": clinic["id"],
        }).json()
        assert note["filter_id"] == clinic["id"]
        assert all(row["name"] != "clinic notes" for row in client.get("/api/sources?main=1").json())
        assert any(row["id"] == note["id"] for row in client.get(f"/api/sources?filter_id={clinic['id']}").json())
    finally:
        httpd.shutdown()
        _close(client)


def test_a_chat_export_becomes_cases_and_a_repeated_line():
    turns = parse_chat("[12.03.24, 14:22:05] Clinic: Open 9 to 17\non Sunday too")
    assert turns[0]["name"] == "Clinic"
    assert "Sunday" in turns[0]["text"]

    client = _client()
    try:
        export = "\n".join([
            "12/03/2024, 14:22 - Anna: Are you open Sunday?",
            "12/03/2024, 14:25 - Clinic: We are open 9 to 17 on weekdays.",
            "12/03/2024, 15:01 - Anna: And Monday?",
            "12/03/2024, 15:02 - Clinic: We are open 9 to 17 on weekdays.",
        ])
        src = client.post("/api/sources/paste", json={"name": "wa.txt", "text": export}).json()
        got = client.post(f"/api/sources/{src['id']}/chat", json={})
        assert got.status_code == 200, got.text
        assert got.json()["mine"] == "Clinic"
        assert got.json()["added_cases"] == 2
        assert got.json()["added_rules"] == 1
        again = client.post(f"/api/sources/{src['id']}/chat", json={})
        assert again.json()["added_cases"] == 0
        assert again.json()["added_rules"] == 0
        rules = client.get("/api/rules").json()
        assert rules[0]["status"] == "draft"
        assert rules[0]["source_id"] == src["id"]
        cases = client.get("/api/cases").json()
        assert len(cases) == 2
        assert all(row["source_id"] == src["id"] for row in cases)
        plain = client.post("/api/sources/paste", json={"name": "note", "text": "Just a note about coats."})
        assert client.post(f"/api/sources/{plain.json()['id']}/chat", json={}).status_code == 400

        labeled = "\n".join([
            "Customer: Do you ship to a PO box?",
            "Shop: We do not ship to PO boxes.",
            "Customer: And on Sunday?",
            "Shop: We do not ship to PO boxes.",
        ])
        other = client.post("/api/sources/paste", json={"name": "thread.txt", "text": labeled}).json()
        read = client.post(f"/api/sources/{other['id']}/chat", json={"mine": "Shop"})
        assert read.json()["added_cases"] == 2
        assert read.json()["added_rules"] == 1
    finally:
        _close(client)


def test_a_long_export_keeps_the_later_questions():
    lines = []
    for i in range(2000):
        lines.append(f"Customer: Question {i} about the blue coat?")
        lines.append(f"Shop: Answer {i} is the one we sent.")
    parsed = read_chat("\n".join(lines), "Shop")
    assert len(parsed["pairs"]) == 2000
    assert "Question 1999" in parsed["pairs"][-1][0]
    assert parsed["pairs"][-1][1].startswith("Answer 1999")
    assert "Answer 1998" in parsed["pairs"][-1][0]

    client = _client()
    try:
        pad = "Customer: " + ("coat " * 40000)
        body = "\n".join([pad, *lines[:40]])
        assert len(body) > 180_000
        src = client.post("/api/sources/paste", json={"name": "export.txt", "text": body}).json()
        assert src["chars"] > 180_000
        got = client.post(f"/api/sources/{src['id']}/chat", json={"mine": "Shop"})
        assert got.status_code == 200, got.text
        assert got.json()["added_cases"] == 20
        cases = client.get("/api/cases").json()
        assert len(cases) == 20
        assert all(row["holdout"] is False for row in cases)
        last = next(row for row in cases if "Question 19" in row["situation"])
        assert last["outcome"].startswith("Answer 19")
    finally:
        _close(client)


def test_a_dialogue_keeps_the_earlier_turns():
    client = _client()
    try:
        text = "\n".join([
            "Guest: I need a double room on Friday.",
            "Desk: A double on Friday is 90 a night.",
            "Manager: I can hold it until 18.",
            "Guest: Can I check in late?",
            "Desk: Check-in is until 22.",
        ])
        src = client.post("/api/sources/paste", json={"name": "thread.txt", "text": text}).json()
        got = client.post(f"/api/sources/{src['id']}/chat", json={"mine": "Desk"})
        assert got.status_code == 200, got.text
        assert got.json()["added_cases"] == 2
        cases = client.get("/api/cases").json()
        late = next(row for row in cases if "late" in row["situation"].lower())
        assert "Friday" in late["situation"]
        assert late["outcome"].startswith("Check-in")
        assert late["holdout"] is False
    finally:
        _close(client)


def test_a_chat_in_a_pile_keeps_its_questions():
    client = _client()
    try:
        chat = "\n".join([
            "Customer: Do you ship to the door?",
            "Shop: We ship to the door.",
            "Customer: And on Sunday?",
            "Shop: Closed on Sunday.",
        ])
        got = client.post(
            "/api/sources/files",
            files=[
                ("file", ("thread.txt", chat.encode(), "text/plain")),
                ("file", ("broken.pdf", b"%PDF-1.4 nope", "application/pdf")),
            ],
        )
        assert got.status_code == 200, got.text
        body = got.json()
        assert body["cases"] == 2
        assert len(body["saved"]) == 1
        assert body["skipped"][0]["reason"] == "could not read it"
        cases = client.get("/api/cases").json()
        assert len(cases) == 2
        sunday = next(row for row in cases if "Sunday" in row["situation"])
        assert "door" in sunday["situation"].lower()
        assert sunday["holdout"] is False
    finally:
        _close(client)


def test_try_uses_the_live_line_and_a_gate_skips_the_model():
    client = _client()
    httpd, base = _server()
    try:
        _model(client, base)
        assert client.post("/api/try", json={"text": " "}).status_code == 400
        made = client.post("/api/rules", json={
            "body": "A person takes tooth questions.",
            "kind": "handoff",
            "gate": True,
            "words": "tooth",
        }).json()
        client.post("/api/rules", json={"body": "We are open 9 to 18 on weekdays.", "kind": "hours"})
        HITS.clear()
        gated = client.post("/api/try", json={"text": "my tooth hurts"})
        assert gated.status_code == 200, gated.text
        assert gated.json()["reason"] == "gate"
        assert HITS == []
        client.patch(f"/api/rules/{made['id']}", json={"status": "shelved"})
        plain = client.post("/api/try", json={"text": "OPEN-LATE today"})
        assert plain.json()["action"] == "reply"
        assert "9 to 18" in plain.json()["text"]
        assert plain.json()["rule"]["kind"] == "hours"
    finally:
        httpd.shutdown()
        _close(client)


def test_compare_shows_the_published_answer_and_the_live_one():
    client = _client()
    httpd, base = _server()
    try:
        _model(client, base)
        rule = client.post("/api/rules", json={"body": "OLD-DOOR is the policy.", "kind": "fact"}).json()
        client.post("/api/cases", json={
            "situation": "Where do parcels go?",
            "outcome": "The side door is for parcels.",
            "holdout": True,
        })
        client.post("/api/publish", json={"note": "v1"})
        client.patch(f"/api/rules/{rule['id']}", json={"body": "NEW-DOOR is the policy."})
        HITS.clear()
        compared = client.post("/api/compare", json={})
        assert compared.status_code == 200, compared.text
        row = compared.json()["rows"][0]
        assert "side door" in row["published"]["text"]
        assert "Parcels use the side door." in row["live"]["text"]
        assert row["published"]["text"] != row["live"]["text"]
        assert len(HITS) == 2
        # the preview does not replace the check
        assert client.get("/api/learn").json()["passed"] == 0
    finally:
        httpd.shutdown()
        _close(client)


def test_two_things_keep_their_notes_and_their_calls():
    client = _client()
    httpd, base = _server()
    try:
        _model(client, base)
        reviews = client.post("/api/things", json={"name": "Reviews", "instrument": "reviews"}).json()
        assert reviews["created"] is True
        assert reviews["added_rules"] >= 1
        again = client.post("/api/things", json={"name": "reviews", "instrument": "reviews"}).json()
        assert again["id"] == reviews["id"]
        assert again["created"] is False
        assert again["added_rules"] == 0
        assert client.post("/api/things", json={"name": "Nope", "instrument": "nope"}).status_code == 400
        assert client.post("/api/things", json={"name": "Main"}).status_code == 400
        assert all(row["name"] != "Nope" for row in client.get("/api/filters").json())

        clinic = client.post("/api/things", json={"name": "Clinic"}).json()
        assert clinic["added_rules"] == 0
        blue = client.post("/api/sources/paste", json={
            "name": "blue door",
            "text": "The parcel hatch is the blue door on Oak Street.",
            "filter_id": clinic["id"],
        }).json()
        red = client.post("/api/sources/paste", json={
            "name": "red door",
            "text": "The parcel hatch is the red door on Pine Street.",
        }).json()
        assert red["filter_id"] is None
        export = "\n".join([
            "12/03/2024, 14:22 - Anna: Are you open Sunday?",
            "12/03/2024, 14:25 - Clinic: We are open 9 to 17 on weekdays.",
            "12/03/2024, 15:01 - Anna: And Monday?",
            "12/03/2024, 15:02 - Clinic: We are open 9 to 17 on weekdays.",
        ])
        chat = client.post("/api/sources/paste", json={
            "name": "sunday",
            "text": export,
            "filter_id": clinic["id"],
        }).json()
        read = client.post(f"/api/sources/{chat['id']}/chat", json={"filter_id": clinic["id"]})
        assert read.status_code == 200, read.text
        chat_cases = [
            row for row in client.get(f"/api/cases?filter_id={clinic['id']}").json()
            if row["source_id"] == chat["id"]
        ]
        assert len(chat_cases) == 2
        assert all(row["source_id"] != chat["id"] for row in client.get("/api/cases?main=1").json())

        client.post("/api/rules", json={"body": "Answer from the notes.", "kind": "fact", "filter_id": clinic["id"]})
        client.post("/api/rules", json={"body": "Answer from the notes.", "kind": "fact"})
        asked = "Where is the parcel hatch?"
        on_clinic = client.post("/api/try", json={"text": asked, "filter_id": clinic["id"]})
        assert on_clinic.status_code == 200, on_clinic.text
        clinic_names = [row["name"] for row in on_clinic.json()["sources"]]
        assert "blue door" in clinic_names
        assert "red door" not in clinic_names
        on_main = client.post("/api/try", json={"text": asked})
        main_names = [row["name"] for row in on_main.json()["sources"]]
        assert "red door" in main_names
        assert "blue door" not in main_names

        assert client.post("/api/publish", json={"filter_id": clinic["id"]}).status_code == 200
        assert client.post("/api/publish", json={}).status_code == 200
        key = client.post("/api/keys", json={"label": "desk"}).json()["token"]
        headers = {"Authorization": "Bearer " + key}
        assert client.post("/v1/handle", headers=headers, json={"text": "hello clinic", "filter": "Clinic"}).status_code == 200
        assert client.post("/v1/handle", headers=headers, json={"text": "hello general"}).status_code == 200
        clinic_calls = client.get(f"/api/learn?filter_id={clinic['id']}").json()["calls"]
        main_calls = client.get("/api/learn").json()["calls"]
        assert any("hello clinic" in row["body"] for row in clinic_calls)
        assert all("hello clinic" not in row["body"] for row in main_calls)
        assert any("hello general" in row["body"] for row in main_calls)

        by_name = {row["name"]: row for row in client.get("/api/board").json()["things"]}
        assert by_name["Clinic"]["files"] == 2
        assert by_name["Clinic"]["live"] >= 1
        assert by_name["General"]["files"] == 1
        assert by_name["Reviews"]["files"] == 0
        assert by_name["Reviews"]["drafts"] >= 1
        assert by_name["Reviews"]["id"] == reviews["id"]

        assert client.delete(f"/api/filters/{clinic['id']}").status_code == 200
        left = client.get("/api/board").json()["things"]
        assert all(row["name"] != "Clinic" for row in left)
        assert any(row["id"] == blue["id"] for row in client.get("/api/sources?main=1").json())
    finally:
        httpd.shutdown()
        _close(client)


def test_the_question_wins_over_the_reply_quoted_above_it():
    client = _client()
    try:
        client.post("/api/cases", json={
            "situation": "Maya: How much is a double room on Friday?",
            "outcome": "A double room on Friday is 120 a night.",
            "holdout": False,
        })
        client.post("/api/cases", json={
            "situation": "Harbor Desk: A double room on Friday is 120 a night.\nSam: How much is the suite?",
            "outcome": "The suite is 180 a night.",
            "holdout": False,
        })
        from app.db import SessionLocal
        from app.work import _examples

        db = SessionLocal()
        try:
            picked = _examples(db, "How much is a double room on Friday?")
            assert picked
            assert "120" in (picked[0].outcome or "")
        finally:
            db.close()
    finally:
        _close(client)
