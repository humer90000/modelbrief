from app.score import chunk_text, dig, judge, loose_json


def test_chunk_moves_forward():
    text = "word " * 2000
    parts = chunk_text(text, size=300, overlap_n=40)
    assert len(parts) > 3
    assert all(len(p) <= 300 for p in parts)


def test_short_text_is_one_piece():
    assert chunk_text("hello there") == ["hello there"]
    assert chunk_text("  ") == []


def test_dig_nested():
    payload = {"entry": [{"messaging": [{"message": {"text": "hi"}}]}]}
    assert dig(payload, "entry.0.messaging.0.message.text") == "hi"
    assert dig({"message": {"text": "yo"}}, "message.text") == "yo"
    assert dig({}, "message.text") is None


def test_judge_numbers_and_handoff():
    assert judge("Refund within 30 days.", "You can refund within 30 days.", "")
    assert not judge("Refund within 30 days.", "Sure thing.", "")
    assert not judge("Refund within 30 days.", "It takes 300 days.", "")
    assert not judge("Keep 30.", "code 300", "30")
    assert judge("Keep 30.", "within 30 days", "30")
    assert not judge("Price is 19.50", "It is 20", "")
    assert not judge("Price is 19.50", "It is 19.501", "")
    assert judge("Ask a person to approve.", "A person needs to approve this.", "")
    assert judge("A person has to take this.", "A colleague will take it.", "")
    assert not judge("A person has to take this.", "I cannot help with that.", "")
    assert not judge("Open 9 to 18.", "We open 10 to 18.", "")
    assert not judge("Open 9 to 18.", "We open 90 to 18.", "")
    assert judge("Open 9 to 18.", "Open 9 to 18.", "")
    assert not judge("Keep the phrase blue ticket.", "All set.", "blue ticket")


def test_loose_json_with_fence():
    raw = 'sure\n```json\n{"action":"reply","text":"ok"}\n```'
    assert loose_json(raw)["action"] == "reply"
