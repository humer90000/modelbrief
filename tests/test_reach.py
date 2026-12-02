"""A reply goes back only when asked. A page, a picture, a voice note, and stock stay on the shelf."""

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, init_db
from app.main import app
from app.outbox import send_mail

SENT = []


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


class Box(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        if self.path.startswith("/about"):
            body = b"<p>We close at 6.</p>"
        elif self.path.startswith("/watch"):
            body = (
                b'<meta property="og:title" content="Shop tour">'
                b'<meta property="og:description" content="A walk through the shop.">'
                b'<ul><li class="comment">Love the blue door.</li></ul>'
            )
        else:
            body = b'<p>The hatch is the blue door.</p><a href="/about">About</a><a href="http://example.com/nope">Out</a>'
        self._send(200, body, "text/html")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) or b""
        SENT.append((self.path, raw))
        if self.path.startswith("/v1/chat"):
            if b"Tool result" in raw:
                text = '{"action":"reply","text":"One coat left."}'
            elif b"image_url" in raw:
                text = "The sign says blue door."
            elif b"ASK-STOCK" in raw:
                text = '{"action":"tool","name":"stock","args":{"sku":"coat"}}'
            else:
                text = "Blue door"
            self._send(200, json.dumps({"choices": [{"message": {"content": text}}]}).encode())
            return
        if self.path.startswith("/v1/audio"):
            self._send(200, b'{"text":"we open at nine"}')
            return
        self._send(200, b'{"ok":true}')

    def _send(self, status, body, ctype="application/json"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _smtp(port_holder):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port_holder.append(sock.getsockname()[1])
    sock.listen(1)
    conn, _ = sock.accept()
    try:
        conn.sendall(b"220 ok\r\n")
        data = False
        buf = b""
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            buf += chunk
            if not data:
                if b"DATA" in buf.upper():
                    data = True
                    conn.sendall(b"354 go\r\n")
                else:
                    conn.sendall(b"250 ok\r\n")
            if data and b"\r\n.\r\n" in buf:
                conn.sendall(b"250 ok\r\n")
                break
        port_holder.append(buf)
    finally:
        conn.close()
        sock.close()


def test_send_only_when_asked_and_the_shelf_can_read():
    SENT.clear()
    client = _client()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Box)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        client.post("/api/rules", json={
            "body": "A person takes refunds.",
            "kind": "handoff",
            "gate": True,
            "words": "refund",
        })
        client.post("/api/publish", json={})
        quiet = client.post("/api/channels", json={
            "name": "WhatsApp",
            "kind": "webhook",
            "text_path": "entry.0.changes.0.value.messages.0.text.body",
            "config": {"reply_kind": "whatsapp", "token": "t", "sender": "99", "api_base": base + "/graph"},
        }).json()
        payload = {"entry": [{"changes": [{"value": {"messages": [{"from": "1555", "text": {"body": "refund please"}}]}}]}]}
        from urllib.parse import urlparse
        hook = urlparse(quiet["hook_url"]).path
        got = client.post(hook, json=payload)
        assert got.status_code == 200, got.text
        assert got.json()["action"] == "handoff"
        assert SENT == []
        client.patch(f"/api/channels/{quiet['id']}", json={"config": {"send": "yes"}})
        again = client.post(hook, json=payload)
        assert again.status_code == 200, again.text
        paths = [path for path, _ in SENT]
        assert "/graph/99/messages" in paths

        held = port = []
        threading.Thread(target=_smtp, args=(held,), daemon=True).start()
        while not held:
            pass
        missed = send_mail({"smtp_host": "127.0.0.1", "smtp_port": held[0], "user": "desk@shop.test"}, "buyer@shop.test", "We open at 9.")
        assert missed == ""
        asked = send_mail({
            "send": "yes",
            "smtp_host": "127.0.0.1",
            "smtp_port": held[0],
            "user": "desk@shop.test",
        }, "buyer@shop.test", "We open at 9.")
        assert asked == "", asked
        while len(held) < 2:
            pass
        assert b"We open at 9." in held[1]

        client.post("/api/providers", json={
            "label": "scripted",
            "kind": "openai",
            "base_url": base + "/v1",
            "model": "scripted",
            "api_key": "",
        })
        page = client.post("/api/sources/url", json={"url": base + "/"}).json()
        assert page["included"] is False
        body = client.get(f"/api/sources/{page['id']}").json()["text"]
        assert "blue door" in body
        assert "close at 6" in body
        assert client.post("/api/sources/url", json={"url": "http://user:pass@example.com/"}).status_code == 400

        post = client.post("/api/sources/post", json={"url": base + "/watch"}).json()
        posted = client.get(f"/api/sources/{post['id']}").json()["text"]
        assert "Shop tour" in posted
        assert "Love the blue door." in posted

        picture = client.post("/api/sources/picture", files={"file": ("sign.png", b"\x89PNG\r\n", "image/png")})
        assert picture.status_code == 200, picture.text
        assert "blue door" in client.get(f"/api/sources/{picture.json()['id']}").json()["text"]
        voice = client.post("/api/sources/voice", files={"file": ("note.wav", b"RIFFxxxx", "audio/wav")})
        assert voice.status_code == 200, voice.text
        assert "we open at nine" in client.get(f"/api/sources/{voice.json()['id']}").json()["text"]

        client.post("/api/connectors/stock", json={"url": base + "/stock"})
        client.post("/api/way", json={"way": "beside"})
        client.post("/api/link", json={"name": "stock", "on": True})
        client.post("/api/rules", json={"body": "Look up stock before you answer.", "kind": "fact"})
        client.post("/api/publish", json={})
        key = client.post("/api/keys", json={"label": "desk"}).json()["token"]
        looked = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + key},
            json={"text": "ASK-STOCK coat"},
        )
        assert looked.status_code == 200, looked.text
        assert looked.json()["steps"][0]["ok"] is True
        assert looked.json()["text"] == "One coat left."
        assert any(path == "/stock" for path, _ in SENT)
    finally:
        httpd.shutdown()
        _close(client)
