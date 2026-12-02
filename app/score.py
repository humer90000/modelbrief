import json
import re


_STOP = {
    "a", "an", "the", "of", "to", "and", "or", "for", "in", "on", "at",
    "is", "it", "this", "that", "with", "from", "by", "as", "be", "are",
    "was", "were", "you", "your", "we", "our", "i",
}


def words(text: str) -> list[str]:
    found = re.findall(r"[a-z0-9']+", (text or "").lower())
    return [w for w in found if w not in _STOP and len(w) > 1]


def overlap(a: str, b: str) -> float:
    wa, wb = set(words(a)), set(words(b))
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = na = nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na == 0 or nb == 0:
        return 0.0
    return dot / ((na ** 0.5) * (nb ** 0.5))


def chunk_text(text: str, size: int = 1100, overlap_n: int = 120) -> list[str]:
    text = (text or "").replace("\r\n", "\n").replace("\x00", "").strip()
    if not text:
        return []
    # parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    # blank-line splits turned a price list into one 40kb slab
    parts: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(n, start + size)
        if end < n:
            cut = text.rfind("\n", start + size // 2, end)
            if cut == -1:
                cut = text.rfind(" ", start + size // 2, end)
            if cut != -1 and cut > start:
                end = cut
        piece = text[start:end].strip()
        if piece:
            parts.append(piece)
        if end >= n:
            break
        nxt = end - overlap_n
        start = nxt if nxt > start else start + 1
    return parts


def _has_num(hay: str, n: str) -> bool:
    # "30" in "300" used to pass the exam
    forms = {n, n.replace(",", "."), n.replace(".", ",")}
    for form in forms:
        if re.search(rf"(?<!\d){re.escape(form)}(?!\d)", hay):
            return True
    return False


def judge(outcome: str, reply: str, must_have: str = "") -> bool:
    reply = reply or ""
    if not reply.strip():
        return False
    reply_l = reply.lower()
    needle = (must_have or "").strip().lower()
    if needle:
        if re.fullmatch(r"\d+(?:[.,]\d+)?", needle):
            if not _has_num(reply_l, needle):
                return False
        elif needle not in reply_l:
            return False
    outcome_l = (outcome or "").lower()
    if any(w in outcome_l for w in ("handoff", "a person", "human")):
        # marks = ("person", "human", "handoff", "colleague", "can't", "cannot", "not sure")
        # "I cannot" was passing a handoff that never named anyone
        marks = ("person", "human", "handoff", "colleague", "staff")
        if not any(w in reply_l for w in marks):
            return False
    nums = set(re.findall(r"\d+(?:[.,]\d+)?", outcome or ""))
    # nums = {n for n in nums if len(n) > 1}
    # a lone 9 in "9 to 18" was ignored, so the wrong hour still passed
    for n in nums:
        if not _has_num(reply, n):
            return False
    if not must_have and not nums and "handoff" not in outcome_l and "a person" not in outcome_l:
        return overlap(outcome, reply) >= 0.28
    return True


def dig(obj, path: str):
    if not path:
        return None
    cur = obj
    for part in path.split("."):
        if part == "":
            return None
        if part.isdigit():
            if not isinstance(cur, list):
                return None
            i = int(part)
            if i >= len(cur):
                return None
            cur = cur[i]
            continue
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    if cur is None:
        return None
    return cur if isinstance(cur, str) else str(cur)


def loose_json(text: str):
    raw = _strip_fence(text)
    if not raw:
        return None
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None


def loose_list(text: str):
    raw = _strip_fence(text)
    if not raw:
        return []
    start, end = raw.find("["), raw.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def _strip_fence(text: str) -> str:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        if raw.endswith("```"):
            raw = raw[: raw.rfind("```")]
    return raw.strip()
