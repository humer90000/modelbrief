import re

import httpx


class ModelError(Exception):
    pass


def _scrub(text: str) -> str:
    text = re.sub(r"sk-[A-Za-z0-9_\-]{6,}", "sk-…", text)
    text = re.sub(r"Bearer\s+\S+", "Bearer …", text, flags=re.I)
    return text


def safe_err(exc: BaseException) -> str:
    return _scrub(str(exc))[:240]


def chat(provider, messages: list[dict]) -> str:
    if not provider.model:
        raise ModelError("model id is empty")
    if provider.kind == "anthropic":
        return _anthropic(provider, messages)
    return _openai(provider, messages)


def embed(provider, texts: list[str]) -> list[list[float]] | None:
    if not texts or not provider.embed_model or provider.kind == "anthropic":
        return None
    url = provider.base_url.rstrip("/") + "/embeddings"
    headers = _bearer(provider)
    out: list[list[float]] = []
    with httpx.Client(timeout=60) as client:
        for i in range(0, len(texts), 32):
            batch = texts[i : i + 32]
            try:
                res = client.post(url, headers=headers, json={"model": provider.embed_model, "input": batch})
            except httpx.HTTPError as exc:
                raise ModelError(safe_err(exc)) from exc
            if res.status_code >= 400:
                raise ModelError(_short(res))
            data = res.json().get("data") or []
            data.sort(key=lambda row: row.get("index", 0))
            out.extend(row["embedding"] for row in data)
    return out


def ping(provider) -> tuple[bool, str]:
    try:
        text = chat(provider, [{"role": "user", "content": "Reply with the single word pong."}])
    except ModelError as exc:
        return False, str(exc)
    if "pong" in text.lower():
        return True, "pong"
    return True, text[:120] or "answered, but not with pong"


def _openai(provider, messages: list[dict]) -> str:
    url = provider.base_url.rstrip("/") + "/chat/completions"
    payload = {"model": provider.model, "messages": messages, "temperature": 0.2}
    with httpx.Client(timeout=90) as client:
        try:
            res = client.post(url, headers=_bearer(provider), json=payload)
        except httpx.HTTPError as exc:
            raise ModelError(safe_err(exc)) from exc
        if res.status_code == 400 and "temperature" in res.text.lower():
            payload.pop("temperature", None)
            try:
                res = client.post(url, headers=_bearer(provider), json=payload)
            except httpx.HTTPError as exc:
                raise ModelError(safe_err(exc)) from exc
    if res.status_code >= 400:
        raise ModelError(_short(res))
    try:
        return res.json()["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise ModelError("odd response from the model") from exc


def _anthropic(provider, messages: list[dict]) -> str:
    system = []
    msgs = []
    for m in messages:
        if m["role"] == "system":
            system.append(m["content"])
        else:
            role = "assistant" if m["role"] == "assistant" else "user"
            msgs.append({"role": role, "content": m["content"]})
    if not msgs:
        msgs = [{"role": "user", "content": "Hello"}]
    body = {"model": provider.model, "max_tokens": 900, "messages": msgs}
    if system:
        body["system"] = "\n".join(system)
    headers = {
        "x-api-key": provider.api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    url = (provider.base_url or "https://api.anthropic.com").rstrip("/") + "/v1/messages"
    with httpx.Client(timeout=90) as client:
        try:
            res = client.post(url, headers=headers, json=body)
        except httpx.HTTPError as exc:
            raise ModelError(safe_err(exc)) from exc
    if res.status_code >= 400:
        raise ModelError(_short(res))
    try:
        blocks = res.json()["content"]
        return "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    except (KeyError, TypeError) as exc:
        raise ModelError("odd response from the model") from exc


def _bearer(provider) -> dict:
    headers = {"content-type": "application/json"}
    if provider.api_key:
        headers["authorization"] = "Bearer " + provider.api_key
    return headers


def _short(res: httpx.Response) -> str:
    text = _scrub(res.text.replace("\n", " "))
    return f"{res.status_code} {text[:220]}"
