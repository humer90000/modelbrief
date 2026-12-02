"""A gate fires on the incoming words, before the model is asked."""

import re

from app.score import overlap


def split_words(raw: str) -> list[str]:
    parts = re.split(r"[,;\n]+", raw or "")
    out = []
    for part in parts:
        phrase = " ".join(part.lower().split())
        if phrase and phrase not in out:
            out.append(phrase)
    return out


def phrase_in(phrase: str, text: str) -> bool:
    phrase = " ".join((phrase or "").lower().split())
    if not phrase:
        return False
    # "tooth" must not trip inside "toothache", and "pay" must not trip inside "paypal"
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", (text or "").lower()) is not None


def gate_hit(rules: list[dict], text: str) -> dict | None:
    for rule in rules:
        if not rule.get("gate"):
            continue
        for phrase in split_words(rule.get("words") or ""):
            if phrase_in(phrase, text):
                return rule
    return None


def gate_action(rule: dict) -> str:
    if rule.get("kind") == "refuse":
        return "refuse"
    return "handoff"


def mark(rule: dict | None) -> dict | None:
    if not rule:
        return None
    return {
        "id": rule.get("id"),
        "kind": rule.get("kind") or "",
        "body": (rule.get("body") or "")[:240],
    }


def pick_rule(rules: list[dict], reply: str, situation: str, action: str) -> dict | None:
    best = None
    best_score = 0.0
    for rule in rules:
        if rule.get("gate"):
            continue
        score = overlap(rule.get("body") or "", reply or "")
        if score == 0 and action == "handoff":
            score = overlap(rule.get("body") or "", situation or "") * 0.5
        if score <= 0:
            continue
        kind = rule.get("kind") or ""
        if action == "handoff" and kind == "handoff":
            score += 0.2
        elif action == "quote" and kind == "price":
            score += 0.2
        elif action == "refuse" and kind in {"limit", "handoff"}:
            score += 0.15
        elif action == "book" and kind in {"hours", "step"}:
            score += 0.15
        if score > best_score:
            best_score = score
            best = rule
    if best is None or best_score < 0.08:
        return None
    return best
