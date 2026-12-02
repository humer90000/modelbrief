import json
import re
import socket
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

from app.calltool import call_tool
from app.db import CallLog, CaseRow, Channel, Chunk, FilterRow, Pack, Provider, Rule, Run, Source, Tool, get_setting, put_setting
from app.gates import gate_action, gate_hit, mark, pick_rule
from app.kinds import ACTIONS, RULE_KINDS
from app.llm import ModelError, chat, embed, ping, safe_err
from app.score import chunk_text, cosine, judge, loose_json, loose_list, overlap

_TEACH = """You speak for this business. Use the rules and the notes. Do not invent prices, fees, dates, stock counts, or policy that is not written there.
If the rules say a person should take it, or you are not sure, hand it off.
If the rules say no, refuse.
A price or a figure is a quote, and only when that number is written in the rules.
Return one JSON object and nothing around it:
{"action":"reply"|"ask"|"handoff"|"refuse"|"quote"|"book","text":"..."}
reply means you can answer. ask means you need one missing detail. handoff means a person takes the conversation. refuse means the answer is no. quote means the text is a figure from the rules. book means a time is reserved and the text says when."""


def clip(text: str, head: int = 14000, tail: int = 2000) -> str:
    text = text or ""
    if len(text) <= head + tail + 20:
        return text
    # middle of a long file is mostly repeated headers. keep both ends.
    return text[:head] + "\n\n[...]\n\n" + text[-tail:]


def linked_tool(db, filter_id: int | None) -> str:
    if filter_id is None:
        return get_setting(db, "tool_main", "")
    row = db.get(FilterRow, filter_id)
    return (row.tool_name or "") if row else ""


def tool_included(db, filter_id: int | None) -> bool:
    if filter_id is None:
        return get_setting(db, "tool_main_on", "") == "1"
    row = db.get(FilterRow, filter_id)
    return bool(row.tool_on) if row else False


def _set_tool_included(db, filter_id: int | None, on: bool):
    if filter_id is None:
        put_setting(db, "tool_main_on", "1" if on else "")
        return
    row = db.get(FilterRow, filter_id)
    if row is not None:
        row.tool_on = bool(on)


def way_of(db, filter_id: int | None) -> str:
    if filter_id is None:
        saved = get_setting(db, "way_main", "")
    else:
        row = db.get(FilterRow, filter_id)
        saved = (row.way or "") if row else ""
    return saved if saved in {"before", "beside"} else ""


def set_way(db, filter_id: int | None, way: str) -> dict:
    _known_filter(db, filter_id)
    way = (way or "").strip().lower()
    if way not in {"before", "beside"}:
        raise ModelError("pick train first, or beside the work")
    if filter_id is None:
        put_setting(db, "way_main", way)
    else:
        row = db.get(FilterRow, filter_id)
        row.way = way
    # train-first takes the instrument back off the next publish. callers keep this version.
    if way == "before":
        _set_tool_included(db, filter_id, False)
    db.commit()
    return {"way": way, "name": linked_tool(db, filter_id), "on": tool_included(db, filter_id)}


def hand_over(db, filter_id: int | None) -> dict:
    # same release as publish. if a tool is attached, this one includes it.
    _known_filter(db, filter_id)
    if linked_tool(db, filter_id):
        _set_tool_included(db, filter_id, True)
        db.commit()
    pack = publish(db, "released", filter_id)
    return {
        "way": way_of(db, filter_id) or "beside",
        "name": linked_tool(db, filter_id),
        "on": tool_included(db, filter_id),
        "version": pack.n,
    }


def link_tool(db, filter_id: int | None, name: str, on: bool | None = None) -> dict:
    # attaching is optional. callers keep the last publish until this is used and published.
    _known_filter(db, filter_id)
    name = (name or "").strip().lower()
    if name and db.query(Tool).filter(Tool.enabled == True, Tool.name == name).first() is None:
        raise ModelError("save that connector first")
    # marking it on only puts the name on the next release. callers keep this one.
    was = linked_tool(db, filter_id)
    was_on = tool_included(db, filter_id)
    if filter_id is None:
        put_setting(db, "tool_main", name)
    else:
        row = db.get(FilterRow, filter_id)
        row.tool_name = name
    if on is None:
        flag = False if name != was else was_on
    elif on and not name:
        raise ModelError("attach one first")
    else:
        flag = bool(on)
    _set_tool_included(db, filter_id, flag)
    db.commit()
    return {"name": name, "on": flag, "way": way_of(db, filter_id)}


def learn_from_call(db, call_id: int, line: str) -> dict:
    # a real reply stays published. the correction is a draft on the same thing.
    call = db.get(CallLog, call_id)
    if call is None:
        raise ModelError("missing call")
    line = " ".join((line or "").split())
    if len(line) < 4:
        raise ModelError("the line is too short")
    situation = (call.body or "").strip()
    if len(situation) < 2:
        raise ModelError("that call had no message")
    filt = call.filter_id
    have = _scoped(db.query(Rule), Rule.filter_id, filt).filter(Rule.body == line).first()
    if have is None:
        have = Rule(body=line, kind="fact", status="draft", filter_id=filt)
        db.add(have)
        db.flush()
    seen = _scoped(db.query(CaseRow), CaseRow.filter_id, filt).filter(CaseRow.situation == situation[:4000]).first()
    if seen is None:
        seen = CaseRow(
            situation=situation[:4000],
            outcome=line[:4000],
            tag="call",
            holdout=True,
            filter_id=filt,
        )
        db.add(seen)
    db.commit()
    db.refresh(have)
    db.refresh(seen)
    return {"rule_id": have.id, "case_id": seen.id, "draft": have.status == "draft"}


def use_lines(db, filter_id: int | None = None) -> int:
    _known_filter(db, filter_id)
    rows = _scoped(db.query(Rule), Rule.filter_id, filter_id).filter(Rule.status == "draft")
    turned = rows.update({Rule.status: "live"}, synchronize_session=False)
    db.commit()
    return turned


def live_rules(db, filter_id: int | None = None) -> list[dict]:
    rows = _scoped(db.query(Rule), Rule.filter_id, filter_id).filter(Rule.status == "live").order_by(Rule.id).all()
    return [
        {"id": r.id, "kind": r.kind, "body": r.body, "gate": bool(r.gate), "words": r.words or ""}
        for r in rows
    ]


def gate_rules(db, filter_id: int | None = None) -> list[dict]:
    """Stop lines apply in practice even while still off."""
    rows = (
        _scoped(db.query(Rule), Rule.filter_id, filter_id)
        .filter(Rule.gate == True)
        .order_by(Rule.id)
        .all()
    )
    return [
        {"id": r.id, "kind": r.kind, "body": r.body, "gate": True, "words": r.words or ""}
        for r in rows
    ]


def published(db, filter_id: int | None = None) -> Pack | None:
    return (
        _scoped(db.query(Pack), Pack.filter_id, filter_id)
        .filter(Pack.live == True)
        .order_by(Pack.id.desc())
        .first()
    )


def resolve_filter(db, name: str) -> int | None:
    name = " ".join((name or "").split())
    if not name or name.lower() in {"main", "default"}:
        return None
    row = db.query(FilterRow).filter(FilterRow.name.ilike(name)).first()
    if row is None:
        raise ModelError("no such filter")
    return row.id


_REACH_CACHE: dict[int, tuple[float, bool]] = {}
_REACH_TTL = 45.0


def forget_reach(provider_id: int | None = None) -> None:
    if provider_id is None:
        _REACH_CACHE.clear()
        return
    _REACH_CACHE.pop(provider_id, None)


def remember_reach(provider_id: int, ok: bool) -> None:
    _REACH_CACHE[provider_id] = (time.time(), ok)


def _listening(provider: Provider) -> bool:
    if not (provider.base_url or "").strip():
        return False
    try:
        parsed = urlparse(provider.base_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port
        if port is None:
            port = 443 if parsed.scheme == "https" else 80
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


def model_up(provider: Provider | None) -> bool:
    """True only when something at the saved address actually answers the model."""
    if provider is None:
        return False
    now = time.time()
    hit = _REACH_CACHE.get(provider.id)
    if hit and now - hit[0] < _REACH_TTL:
        return hit[1]
    if not _listening(provider):
        remember_reach(provider.id, False)
        return False
    ok, _ = ping(provider)
    remember_reach(provider.id, ok)
    return ok


def model_in_use(db) -> Provider | None:
    return db.query(Provider).filter(Provider.in_use == True).first()


def build_messages(
    rules: list[dict],
    examples: list[CaseRow],
    notes: list[str],
    situation: str,
    tools: list[dict] | None = None,
) -> list[dict]:
    lines = [_TEACH, "", "Rules:"]
    if not rules:
        lines.append("(none yet)")
    for rule in rules:
        lines.append(f"[{rule['kind']}] {rule['body']}")
    if examples:
        lines.append("")
        lines.append("How we handled similar ones:")
        for case in examples:
            lines.append("In: " + _example_in(case.situation))
            lines.append("Out: " + _one_line(case.outcome))
    if notes:
        # four full chunks on top of the examples ran past a small local model and the call timed out
        kept = []
        left = 1600
        for note in notes:
            if left < 80:
                break
            piece = (note or "").strip()[: min(700, left)]
            if piece:
                kept.append(piece)
                left -= len(piece)
        lines.append("")
        lines.append("Notes from the files:")
        for note in kept:
            lines.append("---")
            lines.append(note)
    if tools:
        lines.append("")
        lines.append("Tools you may call. One at a time, and only when the notes do not already say it.")
        lines.append('{"action":"tool","name":"slots","args":{"day":"thursday"}}')
        for tool in tools:
            lines.append(f"- {tool['name']}: {tool['blurb']}")
        lines.append("Wait for the result. Do not invent what a tool would have said.")
    return [
        {"role": "system", "content": "\n".join(lines)},
        {"role": "user", "content": situation},
    ]


def do_handle(db, text: str, source: str, log: bool = True, filter_name: str = "") -> dict:
    text = (text or "").strip()
    try:
        filter_id = resolve_filter(db, filter_name)
    except ModelError:
        out = {"ok": False, "action": "handoff", "text": "", "version": 0, "reason": "no such filter"}
        return _finish(db, source, text, out, log, None)
    pack = published(db, filter_id)
    provider = model_in_use(db)
    if not text:
        out = {"ok": False, "action": "ask", "text": "", "version": pack.n if pack else 0, "reason": "empty"}
        return _finish(db, source, text, out, log, filter_id)
    if pack is None:
        out = {"ok": False, "action": "handoff", "text": "", "version": 0, "reason": "nothing published yet"}
        return _finish(db, source, text, out, log, filter_id)
    rules = json.loads(pack.body or "[]")
    hit = gate_hit(rules, text)
    if hit:
        return _gated(db, hit, pack.n, source, text, log, filter_id)
    if provider is None:
        out = {"ok": False, "action": "handoff", "text": "", "version": pack.n, "reason": "no model selected"}
        return _finish(db, source, text, out, log, filter_id)
    file_ids = None
    if pack.files:
        try:
            file_ids = [int(n) for n in json.loads(pack.files)]
        except (TypeError, ValueError):
            file_ids = []
    only = pack.tool_name or ""
    linked = linked_tool(db, filter_id)
    held = [linked] if linked and linked != only else []
    return _answer(
        db, provider, rules, text, pack.n, source, log, filter_id,
        only_tool=only,
        file_ids=file_ids,
        held=held,
    )


def try_live(db, text: str, filter_id: int | None = None) -> dict:
    # practice can ask before any line is on. callers still wait for a release.
    hit = gate_hit(gate_rules(db, filter_id), text)
    if hit:
        return _gated(db, hit, 0, "try", text, False, filter_id)
    rules = live_rules(db, filter_id)
    provider = model_in_use(db)
    if provider is None:
        raise ModelError("pick a model first")
    only = linked_tool(db, filter_id) if tool_included(db, filter_id) else ""
    return _answer(
        db, provider, rules, text, version=0, source="try", log=False, filter_id=filter_id,
        only_tool=only, train=True,
    )


def try_case(db, case_id: int) -> CaseRow:
    case = db.get(CaseRow, case_id)
    if case is None:
        raise ModelError("missing case")
    result = try_live(db, case.situation, case.filter_id)
    case.last_reply = result.get("text") or ""
    case.verdict = None
    case.auto_ok = judge(case.outcome or "", case.last_reply, case.must_have or "")
    case.updated = datetime.now(timezone.utc)
    db.commit()
    return case


def run_drill(db, filter_id: int | None = None) -> dict:
    _known_filter(db, filter_id)
    provider = model_in_use(db)
    if provider is None:
        raise ModelError("pick a model first")
    rules = live_rules(db, filter_id)
    if not rules:
        raise ModelError("turn at least one line on, then run the check")
    usable = _holdouts(db, filter_id)
    note = ""
    if len(usable) > 40:
        usable = usable[:40]
        note = "stopped at 40 cases"
    passed = 0
    for case in usable:
        result = _answer(
            db, provider, rules, case.situation, version=0, source="drill", log=False, filter_id=filter_id,
            train=True,
        )
        case.last_reply = result.get("text") or ""
        case.verdict = None
        case.auto_ok = judge(case.outcome or "", case.last_reply, case.must_have or "")
        case.updated = datetime.now(timezone.utc)
        if case.auto_ok:
            passed += 1
    pack = published(db, filter_id)
    db.add(
        Run(
            pack_id=pack.id if pack else None,
            provider_id=provider.id,
            passed=passed,
            total=len(usable),
            note=note,
            filter_id=filter_id,
        )
    )
    db.commit()
    return learn_snapshot(db, filter_id)


def publish(db, note: str = "", filter_id: int | None = None, release: bool = False, anyway: bool = False) -> Pack:
    _known_filter(db, filter_id)
    # release kept so older callers still pass. customers hear whatever is on, drafts stay out.
    rules = live_rules(db, filter_id)
    if not rules:
        raise ModelError("turn at least one line on, then release")
    if any(not row.get("gate") for row in rules) and model_in_use(db) is None:
        raise ModelError("connect a model first")
    bad = clashes(rules)
    if bad and not anyway:
        raise ModelError("these lines disagree: " + bad[0]["a"] + " / " + bad[0]["b"])
    n = (db.query(Pack.n).order_by(Pack.n.desc()).limit(1).scalar() or 0) + 1
    live = db.query(Pack).filter(Pack.live == True)
    live = live.filter(Pack.filter_id.is_(None) if filter_id is None else Pack.filter_id == filter_id)
    live.update({Pack.live: False}, synchronize_session=False)
    tool = linked_tool(db, filter_id) if tool_included(db, filter_id) else ""
    file_ids = [
        row.id
        for row in _scoped(db.query(Source), Source.filter_id, filter_id).filter(Source.included == True).all()
    ]
    pack = Pack(
        n=n,
        note=(note or "")[:240],
        body=json.dumps(rules),
        live=True,
        filter_id=filter_id,
        tool_name=tool,
        files=json.dumps(file_ids),
    )
    db.add(pack)
    db.commit()
    db.refresh(pack)
    return pack


def restore_release(db, filter_id: int | None = None) -> Pack:
    # customers hear the previous release again. lines from the later one go back to drafts.
    _known_filter(db, filter_id)
    rows = _scoped(db.query(Pack), Pack.filter_id, filter_id).order_by(Pack.n.desc()).all()
    current = next((row for row in rows if row.live), None)
    if current is None:
        raise ModelError("nothing published yet")
    earlier = next((row for row in rows if row.n < current.n), None)
    if earlier is None:
        raise ModelError("nothing earlier")
    current.live = False
    earlier.live = True
    try:
        snap = json.loads(earlier.body or "[]")
    except json.JSONDecodeError:
        snap = []
    keys = {_rule_key(item) for item in snap if isinstance(item, dict)}
    for rule in _scoped(db.query(Rule), Rule.filter_id, filter_id).all():
        item = {"kind": rule.kind, "body": rule.body, "gate": bool(rule.gate), "words": rule.words or ""}
        if _rule_key(item) in keys:
            rule.status = "live"
        elif rule.status == "live":
            rule.status = "draft"
    if filter_id is None:
        put_setting(db, "tool_main", earlier.tool_name or "")
    else:
        row = db.get(FilterRow, filter_id)
        if row is not None:
            row.tool_name = earlier.tool_name or ""
    _set_tool_included(db, filter_id, bool(earlier.tool_name))
    db.commit()
    return earlier


def clashes(rules: list[dict]) -> list[dict]:
    # two hour lines with different numbers will both be willing to answer.
    found = []
    hours = [row for row in rules if row.get("kind") == "hours"]
    for i, left in enumerate(hours):
        nums = set(re.findall(r"\d+", left.get("body") or ""))
        if not nums:
            continue
        for right in hours[i + 1:]:
            other = set(re.findall(r"\d+", right.get("body") or ""))
            if other and nums != other:
                found.append({"a": left.get("body") or "", "b": right.get("body") or ""})
    return found


def business_name(db) -> str:
    saved = get_setting(db, "business_name", "").strip()
    return saved or "General"


def inbox(db) -> dict:
    names = {row.id: row.name for row in db.query(FilterRow).all()}
    business = business_name(db)
    calls = []
    for row in db.query(CallLog).order_by(CallLog.id.desc()).limit(60):
        if row.source in {"try", "drill", "compare"}:
            continue
        thing = business if row.filter_id is None else names.get(row.filter_id, business)
        calls.append(
            {
                "id": row.id,
                "at": _iso(row.at),
                "source": row.source,
                "thing": thing,
                "filter_id": row.filter_id,
                "body": row.body or "",
                "preview": (row.body or "")[:160],
                "reply": row.reply or "",
                "action": row.action,
                "mark": row.mark or "",
                "detail": row.detail or "",
                "version": row.version,
            }
        )
        if len(calls) >= 20:
            break
    drafts = db.query(Rule).filter(Rule.status == "draft").count()
    return {"business": business, "drafts": drafts, "calls": calls}


def compare_answers(db, filter_id: int | None = None) -> dict:
    _known_filter(db, filter_id)
    provider = model_in_use(db)
    if provider is None:
        raise ModelError("pick a model first")
    rules = live_rules(db, filter_id)
    if not rules:
        raise ModelError("turn at least one line on, then run the check")
    pack = published(db, filter_id)
    old = json.loads(pack.body or "[]") if pack else []
    usable = _holdouts(db, filter_id)
    note = ""
    if len(usable) > 8:
        usable = usable[:8]
        note = "showing 8"
    rows = []
    for case in usable:
        if old:
            before = _answer(
                db, provider, old, case.situation, version=pack.n if pack else 0, source="compare", log=False,
                filter_id=filter_id, train=True,
            )
        else:
            before = {"text": "", "action": "handoff", "rule": None}
        after = _answer(
            db, provider, rules, case.situation, version=0, source="compare", log=False,
            filter_id=filter_id, train=True,
        )
        rows.append(
            {
                "id": case.id,
                "situation": case.situation,
                "outcome": case.outcome,
                "published": _side(before, case),
                "live": _side(after, case),
            }
        )
    return {"published": pack.n if pack else 0, "note": note, "rows": rows}


def suggest_rules(db, source_id: int, filter_id: int | None = None) -> tuple[int, bool]:
    src = db.get(Source, source_id)
    if src is None or not (src.text or "").strip():
        raise ModelError("that file is empty")
    provider = model_in_use(db)
    if provider is None:
        raise ModelError("pick a model first")
    messages = [
        {
            "role": "system",
            "content": (
                "Pull rules the business would stand behind from these notes. "
                "Only what is written. JSON array, at most 12 items, no preamble. "
                'Each item is {"kind":"fact|limit|step|handoff|tone|price|hours","body":"one sentence"}.'
            ),
        },
        {"role": "user", "content": clip(src.text)},
    ]
    raw = chat(provider, messages)
    found = loose_list(raw)
    have = {
        r.body.strip().lower()
        for r in _scoped(db.query(Rule), Rule.filter_id, filter_id).all()
    }
    added = 0
    for item in found:
        # qwen 1.5b sends a list of sentences more often than objects
        if isinstance(item, str):
            item = {"body": item}
        if not isinstance(item, dict):
            continue
        body = str(item.get("body") or "").strip()
        if len(body) < 8 or body.lower() in have:
            continue
        kind = str(item.get("kind") or "fact").lower()
        if kind not in RULE_KINDS:
            kind = "fact"
        db.add(Rule(body=body, kind=kind, status="draft", source_id=src.id, filter_id=filter_id))
        have.add(body.lower())
        added += 1
    db.commit()
    return added, bool(found)


def index_source(db, source: Source):
    db.query(Chunk).filter(Chunk.source_id == source.id).delete()
    parts = chunk_text(source.text or "")
    vecs = _vectors(db, parts)
    for i, part in enumerate(parts):
        emb = vecs[i] if vecs and i < len(vecs) else None
        db.add(Chunk(source_id=source.id, ord=i, text=part, embedding=emb))
    db.commit()
    return len(parts)


def reindex_all(db) -> int:
    total = 0
    for src in db.query(Source).all():
        total += index_source(db, src)
    return total


def learn_snapshot(db, filter_id: int | None = None) -> dict:
    target = _target(db)
    cases = _scoped(db.query(CaseRow), CaseRow.filter_id, filter_id).filter(CaseRow.holdout == True).all()
    scored = []
    answered = 0
    for case in cases:
        if not (case.situation or "").strip() or not (case.outcome or "").strip():
            continue
        # a checked case with no reply used to vanish, so 2/2 could hide three more
        if not (case.last_reply or "").strip():
            scored.append((case, False))
            continue
        answered += 1
        if case.verdict == "ok":
            ok = True
        elif case.verdict == "bad":
            ok = False
        else:
            ok = bool(case.auto_ok)
        scored.append((case, ok))
    passed = sum(1 for _, ok in scored if ok)
    total = len(scored)
    runs = _scoped(db.query(Run), Run.filter_id, filter_id).order_by(Run.id.desc()).limit(8).all()
    stalled = False
    if len(runs) >= 3 and total:
        rates = [(0 if not r.total else r.passed / r.total) for r in runs[:3]]
        if max(rates) - min(rates) < 0.03 and rates[0] < target:
            stalled = True
    tags: dict[str, list[int]] = {}
    for case, ok in scored:
        tag = (case.tag or "").strip() or "untagged"
        bucket = tags.setdefault(tag, [0, 0])
        bucket[1] += 1
        bucket[0] += int(ok)
    weak = [
        {"tag": tag, "passed": got, "total": cnt}
        for tag, (got, cnt) in tags.items()
        if cnt and got / cnt < target
    ]
    weak.sort(key=lambda row: row["passed"] / row["total"])
    pack = published(db, filter_id)
    coming = linked_tool(db, filter_id) if tool_included(db, filter_id) else ""
    changed = _rules_drifted(live_rules(db, filter_id), pack, coming)
    drafts = _scoped(db.query(Rule), Rule.filter_id, filter_id).filter(Rule.status == "draft").count()
    live_n = _scoped(db.query(Rule), Rule.filter_id, filter_id).filter(Rule.status == "live").count()
    calls = _scoped(db.query(CallLog), CallLog.filter_id, filter_id).order_by(CallLog.id.desc()).limit(8).all()
    provider = model_in_use(db)
    return {
        "passed": passed,
        "total": total,
        "target": target,
        "stalled": stalled,
        "verdict": _verdict(passed, total, target, stalled, answered),
        "weak": weak,
        "drafts": drafts,
        "live": live_n,
        "since_publish": changed,
        "published": pack.n if pack else 0,
        "model": provider.label if provider else "",
        "model_up": model_up(provider),
        "runs": [
            {
                "id": r.id,
                "passed": r.passed,
                "total": r.total,
                "note": r.note,
                "created": _iso(r.created),
            }
            for r in runs
        ],
        "calls": [
            {
                "id": c.id,
                "at": _iso(c.at),
                "source": c.source,
                "preview": (c.body or "")[:160],
                "body": c.body or "",
                "reply": c.reply or "",
                "action": c.action,
                "version": c.version,
                "ok": c.ok,
                "mark": c.mark or "",
                "detail": c.detail or "",
            }
            for c in calls
        ],
        "misses": _misses(scored),
        "clashes": clashes(live_rules(db, filter_id)),
        "earlier": _earlier(db, filter_id, pack),
    }


def board(db) -> dict:
    things = [_thing_card(db, None, business_name(db), "")]
    for row in db.query(FilterRow).order_by(FilterRow.id).all():
        things.append(_thing_card(db, row.id, row.name, row.instrument or ""))
    return {"things": things}


def _thing_card(db, filter_id: int | None, name: str, instrument: str) -> dict:
    snap = learn_snapshot(db, filter_id)
    files = _scoped(db.query(Source), Source.filter_id, filter_id).count()
    return {
        "id": filter_id,
        "name": name,
        "instrument": instrument,
        "live": snap["live"],
        "drafts": snap["drafts"],
        "files": files,
        "passed": snap["passed"],
        "total": snap["total"],
        "published": snap["published"],
        "tool": linked_tool(db, filter_id) if tool_included(db, filter_id) else "",
        "way": way_of(db, filter_id),
    }


def read_action(raw: str) -> tuple[str, str]:
    turn = read_turn(raw)
    if turn["action"] == "tool":
        # a tool call is not the answer the caller sees
        return "reply", (raw or "").strip()
    return turn["action"], turn["text"]


def read_turn(raw: str) -> dict:
    parsed = loose_json(raw)
    empty = {"action": "reply", "text": (raw or "").strip(), "name": "", "args": {}}
    if not isinstance(parsed, dict):
        return empty
    action = parsed.get("action")
    if action == "tool":
        name = str(parsed.get("name") or "").strip().lower()[:32]
        args = parsed.get("args") if isinstance(parsed.get("args"), dict) else {}
        clean = {}
        for key, val in list(args.items())[:8]:
            if isinstance(val, (str, int, float, bool)) or val is None:
                clean[str(key)[:40]] = val[:200] if isinstance(val, str) else val
        return {"action": "tool", "text": "", "name": name, "args": clean}
    # reply/ask/handoff used to be the whole set. refuse is a no, quote is a figure, book is a reserved time.
    if action not in ACTIONS:
        return empty
    return {"action": action, "text": str(parsed.get("text") or "").strip(), "name": "", "args": {}}


def _answer(
    db, provider, rules, text: str, version: int, source: str, log: bool,
    filter_id: int | None = None, only_tool: str = "", train: bool = False,
    file_ids: list | None = None, held: list | None = None,
) -> dict:
    hit = gate_hit(rules, text)
    if hit:
        return _gated(db, hit, version, source, text, log)
    examples = _examples(db, text, filter_id=filter_id)
    chunks = _chunks(db, provider, text, filter_id=filter_id, file_ids=file_ids)
    notes = [c.text for c in chunks]
    cited = _cited(db, chunks)
    tools = _tool_briefs(db, only_tool, held)
    messages = build_messages(rules, examples, notes, text, tools)
    if train:
        messages[0]["content"] += (
            "\n\nThis is practice. text is the sentence the customer would read. "
            "Write that sentence even when no rule covers the question. The owner will mark it. "
            "Use handoff only when a rule says a person takes it, and still fill text."
        )
    steps: list[dict] = []
    action, reply, reason = "handoff", "", ""
    ok = True
    try:
        for _ in range(3):
            raw = chat(provider, messages)
            turn = read_turn(raw)
            if turn["action"] != "tool":
                action, reply = turn["action"], turn["text"]
                if train and not reply:
                    plain = (raw or "").strip()
                    if plain and not plain.startswith("{"):
                        reply = plain[:500]
                break
            if train:
                name = turn["name"] or "a tool"
                action, reply = "reply", f"It would call {name}. Practice does not call it."
                reason = "practice, the tool was not called"
                steps.append({"name": name, "ok": False, "detail": reason})
                break
            step = _use_tool(db, turn["name"], turn["args"], text, only_tool, train, held)
            steps.append({"name": step["name"], "ok": step["ok"], "detail": step["detail"][:240]})
            messages.append({"role": "assistant", "content": (raw or "")[:1500]})
            messages.append(
                {
                    "role": "user",
                    "content": f"Tool result for {step['name']}: {step['detail'][:800]}",
                }
            )
        else:
            action, reply = "handoff", ""
            reason = "stopped after 3 tool calls"
    except ModelError as exc:
        ok = False
        action, reply, reason = "handoff", str(exc), "model"
    except Exception as exc:
        ok = False
        action, reply, reason = "handoff", safe_err(exc), "model"
    chosen = pick_rule(rules, reply, text, action)
    out = {
        "ok": ok,
        "action": action,
        "text": reply,
        "version": version,
        "reason": reason,
        "rule": mark(chosen),
        "sources": cited,
        "steps": steps,
    }
    return _finish(db, source, text, out, log, filter_id)


def _tool_briefs(db, only: str = "", held: list | None = None) -> list[dict]:
    skip = set(held or [])
    rows = db.query(Tool).filter(Tool.enabled == True).order_by(Tool.id).all()
    if only:
        rows = [row for row in rows if row.name == only]
    rows = [row for row in rows if row.name not in skip]
    return [{"name": row.name, "blurb": row.blurb or row.name} for row in rows]


def _use_tool(db, name: str, args: dict, text: str, only: str = "", train: bool = False, held: list | None = None) -> dict:
    if train:
        return {"name": name or "tool", "ok": False, "detail": "practice, the tool was not called"}
    if (name or "") in set(held or []):
        return {"name": name or "tool", "ok": False, "detail": "still training"}
    if only and (name or "") != only:
        return {"name": name or "tool", "ok": False, "detail": "not on this one"}
    row = db.query(Tool).filter(Tool.enabled == True, Tool.name == name).first()
    if row is None:
        return {"name": name or "tool", "ok": False, "detail": "no such tool"}
    try:
        detail = call_tool(row.url, row.method, row.name, args, text)
        row.last_at = datetime.now(timezone.utc)
        row.last_note = (detail or "")[:180]
        db.commit()
        return {"name": row.name, "ok": True, "detail": detail}
    except Exception as exc:
        row.last_at = datetime.now(timezone.utc)
        row.last_note = "did not answer"
        db.commit()
        return {"name": row.name, "ok": False, "detail": safe_err(exc)}


def _cited(db, chunks: list[Chunk]) -> list[dict]:
    out = []
    for chunk in chunks:
        src = db.get(Source, chunk.source_id)
        out.append({"name": src.name if src else "notes", "text": (chunk.text or "")[:180]})
    return out[:4]


def _ask_line(situation: str) -> str:
    lines = [line.strip() for line in (situation or "").splitlines() if line.strip()]
    if not lines:
        return situation or ""
    return lines[-1]


def _examples(db, text: str, k: int = 4, filter_id: int | None = None) -> list[CaseRow]:
    rows = _scoped(db.query(CaseRow), CaseRow.filter_id, filter_id).filter(CaseRow.holdout == False).all()
    ranked = []
    for case in rows:
        if not (case.situation or "").strip() or not (case.outcome or "").strip():
            continue
        asked = _ask_line(case.situation)
        # overlap on the whole bubble let the previous reply outrank the question under it
        score = overlap(asked, text) + 0.35 * overlap(case.situation or "", text)
        ranked.append((score, case))
    ranked.sort(key=lambda item: item[0], reverse=True)
    picked = [case for score, case in ranked if score > 0][:k]
    if picked:
        return picked
    # nothing close. two recent examples still teach the shape of an answer.
    return [case for _, case in ranked[:2]]


def _chunks(db, provider, text: str, k: int = 4, filter_id: int | None = None, file_ids: list | None = None) -> list[Chunk]:
    # a note dropped on one thing should not answer for another
    if file_ids is not None and not file_ids:
        return []
    query = db.query(Chunk).join(Source, Chunk.source_id == Source.id)
    if filter_id is None:
        query = query.filter(Source.filter_id.is_(None))
    else:
        query = query.filter(Source.filter_id == filter_id)
    if file_ids is not None:
        query = query.filter(Chunk.source_id.in_(file_ids))
    else:
        query = query.filter(Source.included.isnot(False))
    rows = query.all()
    if not rows:
        return []
    qvec = None
    if provider is not None and provider.embed_model:
        try:
            got = embed(provider, [text[:2000]])
            qvec = got[0] if got else None
        except Exception:
            qvec = None
    scored = []
    for chunk in rows:
        if qvec and chunk.embedding:
            vec = chunk.embedding
            if isinstance(vec, str):
                vec = json.loads(vec)
            score = cosine(qvec, vec)
        else:
            score = overlap(chunk.text, text)
        scored.append((score, chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [chunk for score, chunk in scored[:k] if score > 0]


def _vectors(db, parts: list[str]):
    provider = model_in_use(db)
    if not parts or provider is None or not provider.embed_model:
        return None
    try:
        return embed(provider, parts)
    except Exception:
        return None


def _finish(db, source: str, text: str, out: dict, log: bool, filter_id: int | None = None) -> dict:
    rule = out.get("rule") or None
    label = ""
    if isinstance(rule, dict) and (rule.get("kind") or rule.get("body")):
        label = f"{rule.get('kind') or 'rule'}: {(rule.get('body') or '')[:80]}"
    if log:
        db.add(
            CallLog(
                source=source[:80],
                body=(text or "")[:20000],
                reply=(out.get("text") or "")[:20000],
                action=out.get("action") or "",
                version=int(out.get("version") or 0),
                ok=bool(out.get("ok")),
                mark=label[:200],
                detail=_plain_steps(out.get("steps") or []),
                filter_id=filter_id,
            )
        )
        db.commit()
        if out.get("action") == "handoff":
            try:
                _tell_owner(db, text, out.get("text") or "")
            except Exception:
                pass
    out.setdefault("sources", [])
    out.setdefault("steps", [])
    out.setdefault("rule", None)
    return out


def _plain_steps(steps: list[dict]) -> str:
    bits = []
    for step in steps:
        name = step.get("name") or "tool"
        detail = step.get("detail") or ""
        if "practice" in detail:
            continue
        if step.get("ok"):
            bits.append(f"{name} said: {detail[:160]}")
        else:
            bits.append(f"{name} did not answer.")
    return " ".join(bits)[:240]


def _tell_owner(db, text: str, reply: str):
    email = get_setting(db, "notify_email", "").strip()
    chat = get_setting(db, "notify_chat", "").strip()
    if not email and not chat:
        return
    note = "A person is needed.\n" + (text or "")[:500]
    if reply:
        note += "\n" + reply[:500]
    if email:
        channel = db.query(Channel).filter(Channel.kind == "email").first()
        if channel is not None:
            from app.outbox import send_mail

            cfg = dict(channel.config or {})
            cfg["send"] = "yes"
            send_mail(cfg, email, note)
    if chat:
        tg = db.query(Channel).filter(Channel.kind == "telegram").first()
        token = ((tg.config or {}).get("bot_token") or "") if tg is not None else ""
        if token:
            import httpx

            httpx.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat, "text": note[:3500]},
                timeout=8,
            )


def _misses(scored) -> list[dict]:
    out = []
    for case, ok in scored:
        if ok or not (case.last_reply or "").strip():
            continue
        out.append(
            {
                "id": case.id,
                "situation": case.situation,
                "outcome": case.outcome,
                "last_reply": case.last_reply or "",
            }
        )
        if len(out) >= 3:
            break
    return out


def _earlier(db, filter_id: int | None, pack: Pack | None) -> int:
    if pack is None:
        return 0
    prev = (
        _scoped(db.query(Pack), Pack.filter_id, filter_id)
        .filter(Pack.n < pack.n)
        .order_by(Pack.n.desc())
        .first()
    )
    return prev.n if prev else 0


def _rules_drifted(live: list[dict], pack: Pack | None, tool: str = "") -> bool:
    fresh = [_rule_key(item) for item in live]
    if pack is None:
        return bool(fresh) or bool(tool)
    try:
        snap = json.loads(pack.body or "[]")
    except json.JSONDecodeError:
        return True
    old = [_rule_key(item) for item in snap]
    if (pack.tool_name or "") != (tool or ""):
        return True
    return sorted(fresh) != sorted(old)


def _rule_key(item: dict) -> tuple:
    return (
        item.get("kind"),
        (item.get("body") or "").strip(),
        bool(item.get("gate")),
        " ".join((item.get("words") or "").lower().split()),
    )


def _scoped(query, column, filter_id: int | None):
    if filter_id is None:
        return query.filter(column.is_(None))
    return query.filter(column == filter_id)


def _known_filter(db, filter_id: int | None):
    if filter_id is None:
        return
    if db.get(FilterRow, filter_id) is None:
        raise ModelError("no such filter")


def _holdouts(db, filter_id: int | None) -> list[CaseRow]:
    rows = (
        _scoped(db.query(CaseRow), CaseRow.filter_id, filter_id)
        .filter(CaseRow.holdout == True)
        .order_by(CaseRow.id)
        .all()
    )
    return [row for row in rows if (row.situation or "").strip() and (row.outcome or "").strip()]


def _gated(db, rule: dict, version: int, source: str, text: str, log: bool, filter_id: int | None = None) -> dict:
    out = {
        "ok": True,
        "action": gate_action(rule),
        "text": (rule.get("body") or "").strip(),
        "version": version,
        "reason": "gate",
        "rule": mark(rule),
        "sources": [],
        "steps": [],
    }
    return _finish(db, source, text, out, log, filter_id)


def _side(result: dict, case: CaseRow) -> dict:
    text = result.get("text") or ""
    return {
        "text": text,
        "action": result.get("action") or "",
        "ok": judge(case.outcome or "", text, case.must_have or "") if text else False,
        "rule": result.get("rule"),
    }


def _target(db) -> float:
    raw = get_setting(db, "target", "0.9")
    try:
        val = float(raw)
    except ValueError:
        val = 0.9
    if val > 1:
        val = val / 100
    return min(1.0, max(0.1, val))


def _verdict(passed: int, total: int, target: float, stalled: bool, answered: int = 0) -> str:
    if total == 0 or answered == 0:
        return "No checked cases have been run. Add a few with the right outcome, then run the check."
    rate = passed / total
    if stalled:
        return "Three checks in a row barely moved. More of the same cases will not lift this."
    if rate >= target:
        return "Past your line. Publish if these cases are the ones you actually care about."
    return "Under the line. Fix the weak tags, or write the outcome more tightly, and run it again."


def _example_in(text: str, n: int = 280) -> str:
    rows = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not rows:
        return ""
    last = " ".join(rows[-1].split())
    if len(rows) == 1:
        return _one_line(last, n)
    prior = " ".join(" ".join(rows[:-1]).split())
    if len(last) + 3 >= n:
        return _one_line(last, n)
    room = n - len(last) - 3
    if len(prior) > room:
        prior = "…" + prior[-(room - 1):]
    return prior + " / " + last


def _one_line(text: str, n: int = 280) -> str:
    flat = " ".join((text or "").split())
    if len(flat) <= n:
        return flat
    return flat[: n - 1] + "…"


def _iso(value) -> str:
    if value is None:
        return ""
    return value.isoformat()
