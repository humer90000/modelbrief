"""The words the desk and the model share."""

RULE_KINDS = ("fact", "limit", "step", "handoff", "tone", "price", "hours")
ACTIONS = ("reply", "ask", "handoff", "refuse", "quote", "book")


def rule_kind(value: str) -> str:
    value = (value or "fact").lower().strip()
    if value not in RULE_KINDS:
        return "fact"
    return value
