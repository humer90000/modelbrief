"""A missing piece is offered, and putting it there does not invent a second one."""

from fastapi.testclient import TestClient

from app.db import Base, CallLog, SessionLocal, init_db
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


def test_empty_desk_offers_the_missing_pieces():
    c = _client()
    try:
        data = c.get("/api/gaps").json()
        assert data["blockers"] == []
        assert [row["id"] for row in data["notes"]] == ["model"]
        assert [row["id"] for row in data["offers"]] == [
            "chat", "voice", "papers", "service", "sales", "agent",
        ]
        assert data["hidden"] == []
        assert c.post("/api/gaps/nope", json={}).status_code == 404
        assert c.post("/api/gaps/chat", json={"choice": "sms"}).status_code == 400
        assert c.post("/api/cases", json={"situation": "hi", "outcome": ""}).status_code == 400
    finally:
        _close(c)


def test_hide_and_a_key_changes_what_is_offered():
    c = _client()
    try:
        assert c.post("/api/gaps/sales/hide").status_code == 200
        data = c.get("/api/gaps").json()
        assert "sales" not in [row["id"] for row in data["offers"]]
        assert data["hidden"] == ["sales"]
        assert c.post("/api/gaps/sales/show").status_code == 200
        assert "sales" in [row["id"] for row in c.get("/api/gaps").json()["offers"]]
        assert c.post("/api/gaps/nope/hide").status_code == 404

        c.post("/api/keys", json={"label": "site"})
        ids = [row["id"] for row in c.get("/api/gaps").json()["offers"]]
        assert "chat" not in ids
        assert "voice" in ids
    finally:
        _close(c)


def test_setup_voice_once_and_service_counts_as_chat():
    c = _client()
    try:
        first = c.post("/api/gaps/voice", json={})
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["added_rules"] == 4 and body["channel_created"] is True
        second = c.post("/api/gaps/voice", json={}).json()
        assert second["added_rules"] == 0 and second["channel_created"] is False
        names = [row["name"] for row in c.get("/api/channels").json()]
        assert names.count("Phone call") == 1
        gaps = c.get("/api/gaps").json()
        assert "voice" not in [row["id"] for row in gaps["offers"]]

        phone = next(row for row in c.get("/api/channels").json() if row["name"] == "Phone call")
        assert c.patch(f"/api/channels/{phone['id']}", json={"enabled": False}).status_code == 200
        off = c.get("/api/gaps").json()
        assert off["blockers"] == []
        assert "voice" not in [row["id"] for row in off["offers"]]

        made = c.post("/api/gaps/service", json={}).json()
        assert made["channel_created"] is True and made["added_rules"] == 4
        after = [row["id"] for row in c.get("/api/gaps").json()["offers"]]
        assert "service" not in after
        assert "chat" not in after
    finally:
        _close(c)


def test_papers_and_agent_stay_optional():
    c = _client()
    try:
        papers = c.post("/api/gaps/papers", json={}).json()
        assert papers["needs_file"] is True and papers["added_cases"] == 3
        data = c.get("/api/gaps").json()
        assert data["blockers"] == []
        row = next(item for item in data["offers"] if item["id"] == "papers")
        assert row["kind"] == "goto"
        assert c.post("/api/gaps/papers/hide").status_code == 200
        assert "papers" not in [item["id"] for item in c.get("/api/gaps").json()["offers"]]
        assert c.post("/api/gaps/papers/show").status_code == 200

        c.post("/api/sources/paste", json={"name": "guide", "text": "Parcels use the side door."})
        assert "papers" not in [item["id"] for item in c.get("/api/gaps").json()["offers"]]

        agent = c.post("/api/gaps/agent", json={}).json()
        assert agent["needs_tool"] is True
        again = c.get("/api/gaps").json()
        assert again["blockers"] == []
        offer = next(item for item in again["offers"] if item["id"] == "agent")
        assert offer["kind"] == "goto"
    finally:
        _close(c)


def test_chat_hook_and_a_call_becomes_one_case():
    c = _client()
    try:
        made = c.post("/api/gaps/chat", json={"choice": "site"}).json()
        assert made["channel_created"] is True and made["needs_lines"] is True
        assert "chat" not in [row["id"] for row in c.get("/api/gaps").json()["offers"]]
        again = c.post("/api/gaps/chat", json={"choice": "site"}).json()
        assert again["channel_created"] is False
        assert [row["name"] for row in c.get("/api/channels").json()].count("Site chat") == 1

        hook = c.get("/api/channels").json()[0]["hook_url"]
        path = hook.split("/hooks/", 1)[1]
        sent = c.post(f"/hooks/{path}", json={"text": "where do I leave the parcel"})
        assert sent.status_code == 200, sent.text
        call_id = c.get("/api/learn").json()["calls"][0]["id"]
        first = c.post(f"/api/cases/from-call/{call_id}")
        assert first.status_code == 200 and first.json()["created"] is True
        assert first.json()["outcome"] == ""
        second = c.post(f"/api/cases/from-call/{call_id}")
        assert second.json()["created"] is False and second.json()["id"] == first.json()["id"]
        assert len(c.get("/api/cases").json()) == 1

        db = SessionLocal()
        try:
            row = CallLog(source="test", body="   ", reply="", action="ask", ok=False)
            db.add(row)
            db.commit()
            empty_id = row.id
        finally:
            db.close()
        assert c.post(f"/api/cases/from-call/{empty_id}").status_code == 400
    finally:
        _close(c)
