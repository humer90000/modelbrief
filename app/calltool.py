"""Call a URL the owner saved. The model picks the name, not the host."""

import ipaddress
from urllib.parse import urlparse

import httpx

from app.llm import ModelError, _scrub


def clean_url(url: str) -> str:
    raw = (url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("url should start with http")
    if parsed.username or parsed.password:
        raise ValueError("url should not carry a password")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise ValueError("url needs a host")
    if host == "metadata.google.internal":
        raise ValueError("that host is not a tool")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    # link-local is the cloud metadata address. localhost and a lan n8n are fine.
    if ip is not None and ip.is_link_local:
        raise ValueError("that host is not a tool")
    return raw[:400]


def call_tool(url: str, method: str, name: str, args: dict, text: str) -> str:
    url = clean_url(url)
    verb = "get" if (method or "").lower() == "get" else "post"
    with httpx.Client(timeout=8, follow_redirects=False) as client:
        if verb == "get":
            params = {key: "" if val is None else val for key, val in args.items()}
            res = client.get(url, params=params)
        else:
            res = client.post(
                url,
                json={"name": name, "args": args, "text": (text or "")[:500]},
            )
    if 300 <= res.status_code < 400:
        raise ModelError("the tool redirected, call stopped")
    if res.status_code >= 400:
        raise ModelError(f"tool returned {res.status_code}")
    body = _scrub(res.text.replace("\n", " ").strip())
    return body[:1200] or "ok"
