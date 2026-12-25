# E2E: AI chat stream for SHREE AMBA picks SIDE STAND SPLENDOR type from latest dispatch slip (never confirms)
import os, json, time, pytest, requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
CID = "818018d7-8dc2-49c6-b8b1-03cea91ad694"


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "user@factory.com", "password": "user123"}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    d = r.json()
    return d.get("token") or d.get("access_token")


def _chat(token, msg):
    r = requests.post(f"{BASE_URL}/api/ai/chat/stream", json={"message": msg},
                      headers={"Authorization": f"Bearer {token}"}, stream=True, timeout=180)
    assert r.status_code == 200, r.text[:300]
    events = []
    for line in r.iter_lines(decode_unicode=True):
        if line and line.startswith("data:"):
            try:
                events.append(json.loads(line[5:].strip()))
            except Exception:
                pass
    return events


def _summary(events):
    conf = next((e for e in events if e.get("type") == "confirm"), None)
    text = "".join(e.get("text", "") for e in events if e.get("type") == "reply_delta")
    tools = [e.get("tool") for e in events if e.get("type") == "tool_result"]
    rows = ((conf or {}).get("preview") or {}).get("rows") or []
    return conf, rows, text, tools


@pytest.mark.parametrize("run", [1, 2, 3, 4])
def test_untyped_main_message_gets_B(token, run):
    ev = _chat(token, "SHREE AMBA INDUSTRIES ka order: side stand spl 66 pcs")
    conf, rows, text, tools = _summary(ev)
    print(f"run{run} tools={tools} text={text[:200]!r}")
    for r in rows:
        print("  row", r.get("item_name"), r.get("quantity"), r.get("source"), r.get("kit_note"))
    assert conf is not None, f"no confirm; reply={text[:300]}"
    assert conf["tool"] == "create_order"
    ss = [r for r in rows if "SIDE STAND SPLENDOR" in (r.get("item_name") or "")]
    assert ss and ss[0]["item_name"] == "SIDE STAND SPLENDOR (B)"
    assert ss[0]["quantity"] == 66
    assert "1904" in (ss[0].get("kit_note") or "")


@pytest.mark.parametrize("msg", ["Shree Amba ke liye 2 bag side stand splendor",
                                 "shree amba industries - side stand splendor 40 pcs bhejo"])
def test_variant_phrasing_gets_B(token, msg):
    ev = _chat(token, msg)
    conf, rows, text, tools = _summary(ev)
    print(f"{msg!r} tools={tools} text={text[:200]!r}")
    for r in rows:
        print("  row", r.get("item_name"), r.get("quantity"), r.get("variant"), r.get("source"), r.get("kit_note"))
    assert conf is not None, f"no confirm; reply={text[:300]}"
    ss = [r for r in rows if "SIDE STAND SPLENDOR" in (r.get("item_name") or "")]
    assert ss and ss[0]["item_name"] == "SIDE STAND SPLENDOR (B)"


def test_explicit_type_A_kept(token):
    ev = _chat(token, "Shree Amba: side stand splendor A 50 pcs")
    conf, rows, text, tools = _summary(ev)
    print(f"tools={tools} text={text[:200]!r}")
    for r in rows:
        print("  row", r.get("item_name"), r.get("quantity"), r.get("source"), r.get("kit_note"))
    assert conf is not None, f"no confirm; reply={text[:300]}"
    ss = [r for r in rows if "SIDE STAND SPLENDOR" in (r.get("item_name") or "")]
    assert ss and ss[0]["item_name"] == "SIDE STAND SPLENDOR (A)"
    assert ss[0].get("source") != "dispatch_history"


def test_party_habits_regression(token):
    r = requests.get(f"{BASE_URL}/api/ai-learning/habits", params={"party": "SHREE AMBA INDUSTRIES"},
                     headers={"Authorization": f"Bearer {token}"}, timeout=60)
    print(r.status_code, r.text[:400])
    assert r.status_code == 200
    assert isinstance(r.json().get("items"), list)
