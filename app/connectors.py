"""Addresses the owner already runs. The desk calls them. It does not sign in."""

CONNECTORS = [
    {
        "id": "calendar",
        "title": "Google Calendar",
        "name": "calendar",
        "blurb": "Free times, or whether a slot was written on the calendar you already use.",
        "note": "The webhook in n8n or Apps Script that talks to the calendar. This desk does not sign into Google.",
        "ping": {"day": "thursday"},
    },
    {
        "id": "stock",
        "title": "Stock",
        "name": "stock",
        "blurb": "Whether the thing they asked about is on the shelf you already keep.",
        "note": "The webhook that reads your stock. This desk does not sign into the shop.",
        "ping": {"sku": "ping"},
    },
    {
        "id": "sheets",
        "title": "Google Sheets",
        "name": "sheets",
        "blurb": "One row on the sheet you already keep.",
        "note": "The webhook that appends a row. This desk does not sign into Google.",
        "ping": {"values": ["ping"]},
    },
    {
        "id": "n8n",
        "title": "n8n",
        "name": "n8n",
        "blurb": "A workflow you already run.",
        "note": "The n8n webhook URL. The desk posts the name, the args, and the caller's text.",
        "ping": {"event": "ping"},
    },
    {
        "id": "zapier",
        "title": "Zapier",
        "name": "zapier",
        "blurb": "A zap you already run.",
        "note": "The Zapier catch-hook URL.",
        "ping": {"event": "ping"},
    },
    {
        "id": "make",
        "title": "Make",
        "name": "make",
        "blurb": "A scenario you already run.",
        "note": "The Make webhook URL.",
        "ping": {"event": "ping"},
    },
]


def list_connectors(saved: dict) -> list[dict]:
    rows = []
    for item in CONNECTORS:
        tool = saved.get(item["name"])
        rows.append(
            {
                "id": item["id"],
                "title": item["title"],
                "name": item["name"],
                "blurb": item["blurb"],
                "note": item["note"],
                "tool_id": tool["id"] if tool else None,
                "url": tool["url"] if tool else "",
                "last_note": (tool.get("last_note") or "") if tool else "",
                "last_at": (tool.get("last_at") or "") if tool else "",
            }
        )
    return rows


def find_connector(connector_id: str) -> dict:
    found = next((item for item in CONNECTORS if item["id"] == connector_id), None)
    if found is None:
        raise KeyError(connector_id)
    return found
