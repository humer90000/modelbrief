import csv
import email
import json
import re
from html import unescape
from io import BytesIO, StringIO


def extract(name: str, raw: bytes) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext == "pdf":
        return _pdf(raw)
    if ext == "docx":
        return _docx(raw)
    if ext in {"html", "htm"}:
        return _html(raw.decode("utf-8", "replace"))
    if ext == "eml":
        return _eml(raw)
    if ext in {"csv", "tsv"}:
        return _table(raw, ext)
    if ext == "json":
        return _json(raw)
    return raw.decode("utf-8", "replace")


def file_kind(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in {"csv", "tsv", "json"}:
        return "table"
    if ext == "eml":
        return "mail"
    if ext in {"html", "htm"}:
        return "page"
    if ext in {"md", "txt"}:
        return "note"
    return "file"


def _pdf(raw: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(raw))
    pages = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return "\n\n".join(pages)


def _docx(raw: bytes) -> str:
    from docx import Document

    doc = Document(BytesIO(raw))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def _cell(value: str) -> str:
    value = (value or "").replace("\x00", "").replace("\n", " ").strip()
    # a sheet that starts with = is an instruction, not a price
    if value.startswith(("=", "+", "@")) or (value.startswith("-") and not value[1:2].isdigit()):
        value = "'" + value
    return value[:500]


def _records(rows: list, limit: int = 400) -> str:
    dicts = [row for row in rows if isinstance(row, dict)]
    if len(dicts) != len(rows):
        lines = [_cell(row if isinstance(row, str) else json.dumps(row, ensure_ascii=False)) for row in rows[:limit]]
    else:
        head: list[str] = []
        for row in dicts[:limit]:
            for key in row:
                if key not in head:
                    head.append(str(key))
        lines = []
        for row in dicts[:limit]:
            bits = []
            for key in head:
                cell = row.get(key)
                if cell is None or cell == "":
                    continue
                if isinstance(cell, (dict, list)):
                    shown = json.dumps(cell, ensure_ascii=False)
                else:
                    shown = str(cell)
                shown = _cell(shown)
                if shown:
                    bits.append(f"{key}: {shown}")
            if bits:
                lines.append("; ".join(bits))
    if len(rows) > limit:
        lines.append(f"[... stopped at {limit} rows]")
    return "\n".join(lines)


def _table(raw: bytes, ext: str) -> str:
    text = raw.decode("utf-8-sig", "replace")
    if not text.strip():
        return ""
    first = text.splitlines()[0]
    if ext == "tsv" or first.count("\t") > first.count(","):
        delim = "\t"
    elif first.count(";") > first.count(","):
        delim = ";"
    else:
        delim = ","
    rows = list(csv.reader(StringIO(text), delimiter=delim))
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if len(rows) < 2:
        return ""
    head, body = rows[0], rows[1:401]
    lines = []
    for row in body:
        bits = []
        for key, cell in zip(head, row):
            shown = _cell(cell)
            if shown:
                bits.append(f"{(key or 'col').strip()}: {shown}")
        if len(row) > len(head):
            for cell in row[len(head):]:
                shown = _cell(cell)
                if shown:
                    bits.append(shown)
        if bits:
            lines.append("; ".join(bits))
    if len(rows) > 401:
        lines.append("[... stopped at 400 rows]")
    return "\n".join(lines)


def _json(raw: bytes) -> str:
    data = json.loads(raw.decode("utf-8-sig", "replace"))
    if isinstance(data, list):
        return _records(data)
    if isinstance(data, dict):
        for key in ("items", "products", "rows", "data", "messages"):
            if isinstance(data.get(key), list) and data[key]:
                return _records(data[key])
        lines = []
        for key, value in list(data.items())[:80]:
            if isinstance(value, (str, int, float, bool)) or value is None:
                shown = "" if value is None else _cell(str(value))
                if shown:
                    lines.append(f"{key}: {shown}")
        return "\n".join(lines)
    return _cell(str(data))


def _html(raw: str) -> str:
    raw = re.sub(r"(?is)<script.*?>.*?</script>", " ", raw)
    raw = re.sub(r"(?is)<style.*?>.*?</style>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"[ \t]+", " ", unescape(raw))


def _eml(raw: bytes) -> str:
    msg = email.message_from_bytes(raw)
    bits = []
    if msg.get("from"):
        bits.append("From: " + msg.get("from"))
    if msg.get("subject"):
        bits.append("Subject: " + msg.get("subject"))
    plain = []
    html = []
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.is_multipart():
            continue
        payload = part.get_payload(decode=True) or b""
        charset = part.get_content_charset() or "utf-8"
        text = payload.decode(charset, "replace")
        kind = part.get_content_type()
        if kind == "text/plain":
            plain.append(text)
        elif kind == "text/html":
            html.append(text)
    if plain:
        bits.extend(plain)
    elif html:
        # a lot of saved mail has no plain part
        bits.append(_html("\n".join(html)))
    return "\n\n".join(bits)
