"""A saved chat, already exported. Nothing here connects WhatsApp or the mailbox."""

import re

from app.db import CaseRow, Rule

_WA = re.compile(
    r"^\[?"
    r"(\d{1,4}[./]\d{1,2}[./]\d{1,4}),?\s+"
    r"\d{1,2}[:.]\d{2}(?::\d{2})?(?:\s*[ap]m)?"
    r"\]?"
    r"(?:\s+-\s+|\s+)"
    r"([^:]{1,80}):\s*(.*)$",
    re.I,
)
_WA_HEAD = re.compile(r"^\[?\d{1,4}[./]\d{1,2}[./]\d{1,4}", re.I)
_LAB = re.compile(r"^([A-Za-z][\w .'-]{0,40}):\s+(\S.*)$")


NOTE_KEEP = 180_000
# a few thousand real turns, still under the 15mb upload
CHAT_KEEP = 8_000_000
# a garbage file of "A: hi / B: ok" must not insert a few hundred thousand rows
PAIR_KEEP = 20_000


def kept_text(text: str) -> str:
    text = (text or "").replace("\x00", "").strip()
    if not text:
        return ""
    # a chat has to stay whole, or the questions past the first slice never get stored
    if parse_chat(text):
        return text[:CHAT_KEEP]
    return text[:NOTE_KEEP]


def parse_chat(text: str) -> list[dict]:
    turns = _whatsapp(text or "")
    if turns:
        return turns
    labeled = _labeled(text or "")
    names = []
    for turn in labeled:
        if turn["name"] not in names:
            names.append(turn["name"])
    if len(labeled) >= 2 and len(names) == 2:
        return labeled
    # Guest, the desk, and a manager. A page with a few colons is not a thread.
    if len(labeled) >= 4 and 3 <= len(names) <= 8:
        lines = [line for line in (text or "").replace("\r\n", "\n").split("\n") if line.strip()]
        if lines and len(labeled) >= int(len(lines) * 0.8):
            return labeled
    return []


def read_chat(text: str, mine: str = "") -> dict:
    turns = parse_chat(text)
    if len(turns) < 2:
        raise ValueError("that file is not a chat export")
    names: list[str] = []
    for turn in turns:
        if turn["name"] not in names:
            names.append(turn["name"])
    wanted = " ".join((mine or "").split())
    if not wanted:
        wanted = names[1] if len(names) > 1 else names[0]
    real = next((name for name in names if name.lower() == wanted.lower()), None)
    if real is None:
        raise ValueError("that name is not in the file")
    pairs: list[tuple[str, str]] = []
    pending: list[str] = []
    recent: list[str] = []
    for turn in turns:
        said = (turn["text"] or "").strip()
        if not said:
            continue
        who = turn["name"]
        if who.lower() != real.lower():
            pending.append(said)
            recent.append(f"{who}: {said}")
            continue
        question = " ".join(pending).strip()
        pending = []
        if len(question) < 2 or len(said) < 2:
            recent.append(f"{who}: {said}")
            continue
        # the question, plus the turns that led to it, not only the last bubble
        window = recent[-6:]
        situation = "\n".join(window).strip() or question
        pairs.append((situation, said))
        recent.append(f"{who}: {said}")
    rules = _repeated(pairs)
    # pairs[:40] dropped a real export after the first forty
    kept = pairs[:PAIR_KEEP]
    return {
        "speakers": names,
        "mine": real,
        "pairs": kept,
        "rules": rules,
        "pair_count": len(pairs),
    }


def import_chat(db, source, mine: str, filter_id: int | None) -> dict:
    parsed = read_chat(source.text or "", mine)
    have_cases = {
        (row.situation or "").strip().lower()
        for row in db.query(CaseRow).filter(CaseRow.filter_id == filter_id if filter_id else CaseRow.filter_id.is_(None))
    }
    have_rules = {
        (row.body or "").strip().lower()
        for row in db.query(Rule).filter(Rule.filter_id == filter_id if filter_id else Rule.filter_id.is_(None))
    }
    added_cases = 0
    added_rules = 0
    for situation, outcome in parsed["pairs"]:
        if situation.lower() in have_cases:
            continue
        db.add(
            CaseRow(
                situation=situation[:4000],
                outcome=outcome[:4000],
                tag="chat",
                # holdout=True kept the chat out of later answers and only fed the check
                holdout=False,
                source_id=source.id,
                filter_id=filter_id,
            )
        )
        have_cases.add(situation.lower())
        added_cases += 1
    for body in parsed["rules"]:
        if body.lower() in have_rules or len(body) < 8:
            continue
        db.add(
            Rule(
                body=body[:2000],
                kind="fact",
                status="draft",
                source_id=source.id,
                filter_id=filter_id,
            )
        )
        have_rules.add(body.lower())
        added_rules += 1
    db.commit()
    return {
        "added_cases": added_cases,
        "added_rules": added_rules,
        "speakers": parsed["speakers"],
        "mine": parsed["mine"],
    }


def _repeated(pairs: list[tuple[str, str]]) -> list[str]:
    # same reply twice in a row in the export, not scattered repeats on different questions
    rules: list[str] = []
    prev_key = ""
    streak = 0
    first_body = ""
    for _, outcome in pairs:
        key = " ".join(outcome.split()).lower()
        body = " ".join(outcome.split())
        if len(key) < 8:
            prev_key = ""
            streak = 0
            continue
        if key == prev_key:
            streak += 1
        else:
            prev_key = key
            streak = 1
            first_body = body
        if streak >= 2:
            line = first_body
            if line[-1] not in ".!?":
                line += "."
            if line not in rules:
                rules.append(line)
    return rules


def _whatsapp(text: str) -> list[dict]:
    turns: list[dict] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        found = _WA.match(line)
        if found:
            name = " ".join(found.group(2).split())
            body = found.group(3).strip()
            if name:
                turns.append({"name": name[:80], "text": body})
            continue
        if _WA_HEAD.match(line):
            # "messages are encrypted" and the other system lines have a date and no speaker
            continue
        if turns:
            extra = line.strip()
            if extra:
                turns[-1]["text"] = (turns[-1]["text"] + " " + extra).strip()
    return turns


def _labeled(text: str) -> list[dict]:
    turns = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        found = _LAB.match(raw.strip())
        if not found:
            continue
        name = " ".join(found.group(1).split())
        if name.lower() in {"from", "to", "subject", "date", "sent", "cc", "bcc"}:
            continue
        turns.append({"name": name[:80], "text": found.group(2).strip()})
    return turns
