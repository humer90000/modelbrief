"""A page, a picture, a voice note, or a public post. Stored as text. Nothing is connected."""

import base64
import re
from html import unescape
from urllib.parse import urljoin, urlparse

import httpx

from app.calltool import clean_url
from app.ingest import _html
from app.llm import ModelError, chat


def read_site(url: str, pages: int = 6) -> str:
    start = clean_url(url)
    host = (urlparse(start).hostname or "").lower()
    seen: list[str] = []
    queue = [start]
    chunks: list[str] = []
    with httpx.Client(timeout=8, follow_redirects=False) as client:
        while queue and len(seen) < pages:
            page = queue.pop(0)
            if page in seen:
                continue
            seen.append(page)
            res = client.get(page)
            if 300 <= res.status_code < 400:
                hop = urljoin(page, res.headers.get("location") or "")
                clean_url(hop)
                if (urlparse(hop).hostname or "").lower() == host and hop not in seen:
                    queue.append(hop)
                continue
            if res.status_code >= 400:
                continue
            raw = res.text[:400_000]
            text = _html(raw).strip()
            if text:
                chunks.append(text)
            if len(seen) == 1:
                for link in _same_host(raw, page, host)[:12]:
                    if link not in seen and link not in queue:
                        queue.append(link)
            if sum(len(part) for part in chunks) > 180_000:
                break
    body = "\n\n".join(chunks).strip()
    if not body:
        raise ModelError("that page had no text")
    return body[:180_000]


def read_post(url: str) -> str:
    page = clean_url(url)
    with httpx.Client(timeout=8, follow_redirects=False) as client:
        res = client.get(page)
    if res.status_code >= 400:
        raise ModelError(f"that page returned {res.status_code}")
    raw = res.text[:500_000]
    title = _meta(raw, "og:title") or _tag(raw, "title")
    desc = _meta(raw, "og:description")
    comments = _comments(raw)
    bits = []
    if title:
        bits.append(title)
    if desc:
        bits.append(desc)
    bits.extend(comments[:40])
    if not bits:
        plain = _html(raw).strip()
        if plain:
            bits.append(plain[:8000])
    body = "\n".join(bits).strip()
    if not body:
        raise ModelError("that post had no text")
    return body[:180_000]


def see_image(provider, name: str, raw: bytes) -> str:
    if provider is None:
        raise ModelError("connect a model that can see")
    if provider.kind == "anthropic":
        raise ModelError("this model does not take a picture")
    if not raw:
        raise ModelError("empty picture")
    mime = "image/jpeg" if name.lower().endswith((".jpg", ".jpeg")) else "image/png"
    encoded = base64.b64encode(raw[:4_000_000]).decode()
    text = chat(
        provider,
        [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Read the words in this picture. Plain text only."},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
                ],
            }
        ],
    )
    text = (text or "").strip()
    if len(text) < 2:
        raise ModelError("the picture had no words")
    return text[:180_000]


def hear(provider, name: str, raw: bytes) -> str:
    if provider is None:
        raise ModelError("connect a model that can hear")
    if not raw:
        raise ModelError("empty recording")
    url = provider.base_url.rstrip("/") + "/audio/transcriptions"
    headers = {}
    if provider.api_key:
        headers["authorization"] = "Bearer " + provider.api_key
    with httpx.Client(timeout=60) as client:
        res = client.post(
            url,
            headers=headers,
            data={"model": provider.model or "whisper-1"},
            files={"file": (name or "note.wav", raw[:8_000_000], "application/octet-stream")},
        )
    if res.status_code >= 400:
        raise ModelError(res.text[:200] or "the recording was not read")
    try:
        text = (res.json().get("text") or "").strip()
    except Exception as exc:
        raise ModelError("odd response from the model") from exc
    if len(text) < 2:
        raise ModelError("the recording had no words")
    return text[:180_000]


def _same_host(raw: str, page: str, host: str) -> list[str]:
    found = []
    for href in re.findall(r'(?is)href=["\']([^"\']+)["\']', raw):
        if href.startswith(("#", "mailto:", "javascript:")):
            continue
        absolute = urljoin(page, href)
        parsed = urlparse(absolute)
        if (parsed.hostname or "").lower() != host or parsed.scheme not in {"http", "https"}:
            continue
        clean = absolute.split("#")[0]
        if clean not in found:
            found.append(clean)
    return found


def _meta(raw: str, prop: str) -> str:
    match = re.search(
        rf'(?is)<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']',
        raw,
    )
    if match is None:
        match = re.search(
            rf'(?is)<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']',
            raw,
        )
    return unescape(match.group(1)).strip() if match else ""


def _tag(raw: str, tag: str) -> str:
    match = re.search(rf"(?is)<{tag}[^>]*>(.*?)</{tag}>", raw)
    if match is None:
        return ""
    return re.sub(r"\s+", " ", unescape(re.sub(r"(?s)<[^>]+>", " ", match.group(1)))).strip()


def _comments(raw: str) -> list[str]:
    bits = []
    for chunk in re.findall(r'(?is)<(?:li|p|div)[^>]*class=["\'][^"\']*comment[^"\']*["\'][^>]*>(.*?)</(?:li|p|div)>', raw):
        text = re.sub(r"\s+", " ", unescape(re.sub(r"(?s)<[^>]+>", " ", chunk))).strip()
        if len(text) >= 2:
            bits.append(text)
    return bits
