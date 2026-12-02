"""Jobs, tables, and the ways a message actually arrives."""

from urllib.parse import urlparse

from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, init_db
from app.ingest import extract
from app.main import app
from app.work import build_messages, read_action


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


def test_a_job_lands_as_drafts_and_a_second_load_adds_nothing():
    client = _client()
    try:
        stranger = TestClient(app)
        assert stranger.get("/api/jobs").status_code == 401

        res = client.get("/api/jobs")
        assert res.status_code == 200
        body = res.json()
        ids = [job["id"] for job in body["jobs"]]
        assert {"shop", "food", "creator", "inbox", "office", "tutor"} <= set(ids)
        assert len(body["methods"]) == 5
        shop = next(job for job in body["jobs"] if job["id"] == "shop")
        assert any(rule["kind"] == "price" for rule in shop["rules"])

        first = client.post("/api/jobs/shop/load")
        assert first.status_code == 200
        assert first.json()["added_rules"] == 8
        assert first.json()["added_cases"] == 6
        again = client.post("/api/jobs/shop/load")
        assert again.json()["added_rules"] == 0
        assert again.json()["added_cases"] == 0

        rules = client.get("/api/rules").json()
        assert rules
        assert {row["status"] for row in rules} == {"draft"}
        learn = client.get("/api/learn").json()
        assert learn["published"] == 0
        assert client.post("/api/jobs/nope/load").status_code == 404

        food = client.post("/api/jobs/food/load")
        assert food.json()["added_rules"] == 4
    finally:
        _close(client)


def test_tables_reject_junk_and_keep_a_formula_from_looking_like_one():
    pulled = extract(
        "prices.csv",
        b"sku,note\nA1,=HYPERLINK(\"http://evil\")\nB2,6\n",
    )
    assert "sku: A1" in pulled
    assert "'=HYPERLINK" in pulled
    assert "note: 6" in pulled

    europe = extract("prices.csv", "name;price\nTea;3\n".encode())
    assert "name: Tea" in europe
    assert "price: 3" in europe

    catalog = extract(
        "goods.json",
        b'{"products":[{"name":"Mug","price":9},{"name":"Bowl","price":12}]}',
    )
    assert "name: Mug" in catalog
    assert "price: 12" in catalog

    client = _client()
    try:
        saved = client.post(
            "/api/sources/file",
            files={"file": ("prices.csv", b"sku,note\nA1,=CMD()\n", "text/csv")},
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["kind"] == "table"
        detail = client.get(f"/api/sources/{saved.json()['id']}")
        assert detail.status_code == 200
        assert "'=CMD()" in detail.json()["text"]

        empty = client.post(
            "/api/sources/file",
            files={"file": ("empty.csv", b"sku,note\n", "text/csv")},
        )
        assert empty.status_code == 400

        bad = client.post(
            "/api/sources/file",
            files={"file": ("nope.json", b"{not json", "application/json")},
        )
        assert bad.status_code == 400

        blank = client.post(
            "/api/sources/file",
            files={"file": ("blank.txt", b"   \n", "text/plain")},
        )
        assert blank.status_code == 400
    finally:
        _close(client)


def test_messages_arrive_as_json_as_a_form_and_as_a_verify_check():
    client = _client()
    try:
        made = client.post(
            "/api/channels",
            json={
                "name": "WhatsApp",
                "kind": "webhook",
                "text_path": "entry.0.changes.0.value.messages.0.text.body",
                "config": {"alt_path": "entry.0.changes.0.value.messages.0.image.caption"},
            },
        )
        assert made.status_code == 200, made.text
        hook = urlparse(made.json()["hook_url"]).path
        secret = hook.rstrip("/").rsplit("/", 1)[-1]

        missed = client.get(hook, params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "SECRET-CHALLENGE"})
        assert missed.status_code == 403
        assert "SECRET-CHALLENGE" not in missed.text

        ok = client.get(hook, params={"hub.mode": "subscribe", "hub.verify_token": secret, "hub.challenge": "chal-19"})
        assert ok.status_code == 200
        assert ok.text == "chal-19"

        cloud = {
            "entry": [
                {"changes": [{"value": {"messages": [{"text": {"body": "UNIQUE-COAT-TEXT"}}]}}]}
            ]
        }
        posted = client.post(hook, json=cloud)
        assert posted.status_code == 200, posted.text
        calls = client.get("/api/learn").json()["calls"]
        assert any("UNIQUE-COAT-TEXT" in call["body"] for call in calls)

        caption = {
            "entry": [
                {"changes": [{"value": {"messages": [{"image": {"caption": "UNIQUE-CAPTION-TEXT"}}]}}]}
            ]
        }
        posted = client.post(hook, json=caption)
        assert posted.status_code == 200
        calls = client.get("/api/learn").json()["calls"]
        assert any("UNIQUE-CAPTION-TEXT" in call["body"] for call in calls)

        sms = client.post(
            "/api/channels",
            json={"name": "Phone", "kind": "webhook", "text_path": "Body"},
        )
        phone = urlparse(sms.json()["hook_url"]).path
        form = client.post(
            phone,
            content=b"Body=UNIQUE-SMS-TEXT&From=%2B15551212",
            headers={"content-type": "application/x-www-form-urlencoded"},
        )
        assert form.status_code == 200, form.text
        calls = client.get("/api/learn").json()["calls"]
        assert any("UNIQUE-SMS-TEXT" in call["body"] for call in calls)

        junk = client.post(phone, content=b"<xml></xml>", headers={"content-type": "text/xml"})
        assert junk.status_code == 400
        empty = client.post(phone, content=b"   ", headers={"content-type": "application/json"})
        assert empty.status_code == 400
    finally:
        _close(client)


def test_refuse_and_quote_are_actions_and_a_lecture_is_not():
    assert read_action('{"action":"refuse","text":"We do not ship there."}') == (
        "refuse",
        "We do not ship there.",
    )
    assert read_action('{"action":"quote","text":"Standard shipping is 6."}')[0] == "quote"
    action, text = read_action("Here is a tutorial about returns.")
    assert action == "reply"
    assert "tutorial" in text

    tone = {"body": "Sound like a person, short.", "kind": "tone"}
    client = _client()
    try:
        saved = client.post("/api/rules", json=tone)
        assert saved.json()["kind"] == "tone"
        nope = client.post("/api/rules", json={"body": "Long enough.", "kind": "nope"})
        assert nope.json()["kind"] == "fact"
    finally:
        _close(client)

    messages = build_messages([tone], [], [], "hello")
    assert "refuse" in messages[0]["content"]
    assert "quote" in messages[0]["content"]
