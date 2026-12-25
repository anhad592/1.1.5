"""Plain-text chat criterion: SSE stream responds to a real prompt, streams
multiple events, calls the search_customers tool, and persists history."""
import json

import httpx

BASE_URL = "http://localhost:8001"


def _login():
    r = httpx.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": "qa_tester", "password": "QaTemp#2026"},
        timeout=30,
    )
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _parse_sse(raw: str):
    events = []
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            payload = line[len("data:"):].strip()
            if payload:
                try:
                    events.append(json.loads(payload))
                except json.JSONDecodeError:
                    pass
    return events


def test_plain_text_chat_search_customer_streams_and_persists():
    token = _login()
    headers = {"Authorization": f"Bearer {token}"}

    with httpx.Client(timeout=90.0) as client:
        with client.stream(
            "POST",
            f"{BASE_URL}/api/ai/chat/stream",
            headers=headers,
            json={"message": "Search customer ARUN"},
        ) as resp:
            assert resp.status_code == 200, resp.read()
            assert "text/event-stream" in resp.headers.get("content-type", "")
            raw = ""
            for chunk in resp.iter_text():
                raw += chunk

    events = _parse_sse(raw)
    assert len(events) > 1, f"expected multiple SSE events, got {events}"

    error_events = [e for e in events if e.get("type") == "error"]
    assert not error_events, f"AI chat returned an error event: {error_events}"

    session_events = [e for e in events if e.get("type") == "session"]
    assert session_events, events
    session_id = session_events[0]["session_id"]

    tool_results = [e for e in events if e.get("type") == "tool_result"]
    assert any(e.get("tool") == "search_customers" for e in tool_results), (
        f"expected a search_customers tool_result, got tools: "
        f"{[e.get('tool') for e in tool_results]}"
    )

    reply_text = "".join(
        e.get("text", "") for e in events if e.get("type") == "reply_delta"
    )
    assert reply_text.strip(), "expected a non-empty text reply"

    # History persists under the session.
    hist = httpx.get(
        f"{BASE_URL}/api/ai/chat/sessions/{session_id}", headers=headers, timeout=30
    )
    assert hist.status_code == 200, hist.text
    messages = hist.json().get("messages", [])
    assert any(m.get("role") == "user" for m in messages)
    assert any(m.get("role") == "assistant" for m in messages)
