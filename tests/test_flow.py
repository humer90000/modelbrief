from fastapi.testclient import TestClient

from app.main import app


def test_owner_can_keep_a_rule_and_call_it():
    with TestClient(app) as client:
        _walk(client)


def _walk(client):
    res = client.post("/api/setup", json={"password": "correct horse"})
    assert res.status_code == 200

    res = client.post("/api/rules", json={"body": "Returns are accepted within 30 days.", "kind": "fact"})
    assert res.status_code == 200
    assert res.json()["status"] == "live"
    held = res.json()["id"]

    # an ordinary line waits until a model is connected. a stop line can go out without one.
    assert client.post("/api/publish", json={"note": "first"}).status_code == 400
    client.patch(f"/api/rules/{held}", json={"status": "draft"})
    client.post("/api/rules", json={
        "body": "A person takes refunds.",
        "kind": "handoff",
        "gate": True,
        "words": "refund",
    })
    res = client.post("/api/publish", json={"note": "first"})
    assert res.status_code == 200
    assert res.json()["version"] == 1

    res = client.post("/api/keys", json={"label": "shop"})
    token = res.json()["token"]
    assert token.startswith("tnr_")

    # nothing to call the model with, so this stays a handoff
    res = client.post(
        "/v1/handle",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "can I return this?", "meta": {"from": "shop"}},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["action"] == "handoff"
    assert body["version"] == 1

    res = client.post("/v1/handle", json={"text": "hello"})
    assert res.status_code == 401


def test_mailbox_poll_can_run_twice():
    from app.db import Channel, SessionLocal
    from app.mailer import poll_due

    with TestClient(app):
        db = SessionLocal()
        try:
            db.add(
                Channel(
                    name="inbox",
                    kind="email",
                    secret="x",
                    text_path="",
                    config={
                        "host": "127.0.0.1",
                        "port": 1993,
                        "user": "nobody",
                        "password": "nope",
                    },
                    enabled=True,
                )
            )
            db.commit()
            poll_due(db)
            # second pass reads the clock sqlite stored without a timezone
            poll_due(db)
            row = db.query(Channel).one()
            assert row.last_error
            assert row.last_poll is not None
        finally:
            db.close()
