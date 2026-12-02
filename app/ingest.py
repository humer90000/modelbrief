import csv
import email
import json
import re
from html import unescape
from io import BytesIO, StringIO


def _ext_of(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def sniff(name: str, raw: bytes) -> str:
    # the name lies often enough. a pdf renamed .txt still starts with %PDF.
    head = raw[:16]
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        zipped = _zip_kind(raw)
        if zipped:
            return zipped
    if head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff") or head.startswith(b"GIF8"):
        return "image"
    if head.startswith(b"RIFF") and len(raw) >= 12:
        mark = raw[8:12]
        if mark == b"WEBP":
            return "image"
        if mark == b"WAVE":
            return "audio"
    if head.startswith(b"ID3") or head.startswith(b"OggS") or (len(raw) >= 8 and raw[4:8] == b"ftyp"):
        return "audio"
    ext = _ext_of(name)
    if ext in {"pdf", "docx", "xlsx", "html", "htm", "eml", "csv", "tsv", "json", "md"}:
        return ext
    sample = raw[:4000]
    if sample.startswith(b"\xef\xbb\xbf"):
        sample = sample[3:]
    text = sample.decode("utf-8", "replace").lstrip()
    low = text[:240].lower()
    if low.startswith("<!doctype html") or low.startswith("<html") or (low.startswith("<") and "</" in low[:800]):
        return "html"
    if text.startswith("{") or text.startswith("["):
        return "json"
    if low.startswith("mime-version:") or (low.startswith("from:") and "\nsubject:" in low):
        return "eml"
    if ext in {"", "txt", "text"} and _looks_table(text):
        # "12/03/2024, 14:22 - Maya: hi" has one comma on every row, same as a csv
        from app.chats import parse_chat

        if not parse_chat(text):
            return "csv" if "\t" not in text.splitlines()[0] else "tsv"
    return ext or "txt"


def extract(name: str, raw: bytes) -> str:
    ext = sniff(name, raw)
    if ext in {"image", "audio"}:
        raise ValueError("not a text file")
    if ext == "pdf":
        return _pdf(raw)
    if ext == "docx":
        return _docx(raw)
    if ext == "xlsx":
        return _xlsx(raw)
    if ext in {"html", "htm"}:
        return _html(raw.decode("utf-8", "replace"))
    if ext == "eml":
        return _eml(raw)
    if ext in {"csv", "tsv"}:
        return _table(raw, ext)
    if ext == "json":
        return _json(raw)
    return raw.decode("utf-8", "replace")


def file_kind(name: str, raw: bytes = b"") -> str:
    ext = sniff(name, raw) if raw else _ext_of(name)
    if ext in {"csv", "tsv", "json", "xlsx"}:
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


def _zip_kind(raw: bytes) -> str:
    import zipfile

    try:
        names = zipfile.ZipFile(BytesIO(raw)).namelist()
    except zipfile.BadZipFile:
        return ""
    if any(name.startswith("word/") for name in names):
        return "docx"
    if any(name.startswith("xl/") for name in names):
        return "xlsx"
    return ""


def _looks_table(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()][:2]
    if len(lines) < 2:
        return False
    for delim in ("\t", ";", ","):
        if lines[0].count(delim) >= 1 and lines[1].count(delim) == lines[0].count(delim):
            return True
    return False


def _col_index(ref: str) -> int:
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + (ord(ch.upper()) - 64)
    return max(n - 1, 0)


def _xlsx(raw: bytes) -> str:
    import zipfile
    from xml.etree import ElementTree as ET

    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    try:
        book = zipfile.ZipFile(BytesIO(raw))
    except zipfile.BadZipFile:
        return ""
    names = book.namelist()
    sheets = sorted(name for name in names if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"))
    if not sheets:
        return ""
    strings: list[str] = []
    if "xl/sharedStrings.xml" in names:
        root = ET.fromstring(book.read("xl/sharedStrings.xml"))
        for item in root.iter(ns + "si"):
            strings.append("".join(node.text or "" for node in item.iter(ns + "t")))
    root = ET.fromstring(book.read(sheets[0]))
    grid: list[list[str]] = []
    for row in list(root.iter(ns + "row"))[:401]:
        cells: dict[int, str] = {}
        for cell in row.findall(ns + "c"):
            kind = cell.attrib.get("t", "")
            if kind == "inlineStr":
                value = "".join(node.text or "" for node in cell.iter(ns + "t"))
            else:
                node = cell.find(ns + "v")
                value = node.text if node is not None and node.text else ""
                if kind == "s" and value.isdigit():
                    index = int(value)
                    value = strings[index] if index < len(strings) else ""
            cells[_col_index(cell.attrib.get("r", ""))] = value
        if cells:
            width = max(cells) + 1
            grid.append([cells.get(i, "") for i in range(min(width, 40))])
    return _lined(grid)


def _lined(rows: list[list[str]]) -> str:
    rows = [row for row in rows if any((cell or "").strip() for cell in row)]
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
    return _lined(rows)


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
