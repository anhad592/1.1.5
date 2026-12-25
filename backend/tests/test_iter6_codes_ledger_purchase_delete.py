# Iter6: item codes map, code-usage 404, AI resolves by product code (never confirms), throwaway purchase delete
import os, json, pytest, requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")


@pytest.fixture(scope="module")
def s():
    ses = requests.Session()
    r = ses.post(f"{BASE_URL}/api/auth/login", json={"email": "qa_tester", "password": "qa12345"}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text}")
    ses.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return ses


# Codes map
def test_items_codes(s):
    r = s.get(f"{BASE_URL}/api/items/codes", timeout=30)
    assert r.status_code == 200
    d = r.json()
    assert isinstance(d, dict) and len(d) > 100
    assert "JKSS22" in d.values() and "JKSS21" in d.values()


# Unknown code -> 404 with message used by toast
def test_unknown_code_404(s):
    r = s.get(f"{BASE_URL}/api/items/by-code/ZZZ999/usage", timeout=30)
    assert r.status_code == 404
    assert r.json()["detail"] == "No SKU has product code ZZZ999"


def test_lowercase_code_usage(s):
    r = s.get(f"{BASE_URL}/api/items/by-code/jkss22/usage", timeout=60)
    assert r.status_code == 200
    assert r.json()["item"]["product_code"] == "JKSS22"


# AI: product code resolves item, source 'code'. NEVER confirm.
def test_ai_resolves_by_code(s):
    r = s.post(f"{BASE_URL}/api/ai/chat/stream", json={"message": "SHREE AMBA INDUSTRIES ka order: JKSS21 50 pcs"},
               stream=True, timeout=180)
    assert r.status_code == 200, r.text[:300]
    ev = []
    for line in r.iter_lines(decode_unicode=True):
        if line and line.startswith("data:"):
            try:
                ev.append(json.loads(line[5:].strip()))
            except Exception:
                pass
    conf = next((e for e in ev if e.get("type") == "confirm"), None)
    text = "".join(e.get("text", "") for e in ev if e.get("type") == "reply_delta")
    assert conf is not None, f"no confirm; reply={text[:300]}"
    rows = (conf.get("preview") or {}).get("rows") or []
    print([(x.get("item_name"), x.get("quantity"), x.get("source")) for x in rows])
    assert len(rows) == 1
    assert rows[0]["item_name"] == "SIDE STAND SPLENDOR (A)"
    assert rows[0]["quantity"] == 50
    assert rows[0]["source"] == "code"


# Throwaway purchase (no items -> no stock movement): create -> delete -> gone
def test_throwaway_purchase_delete(s):
    sups = s.get(f"{BASE_URL}/api/suppliers", timeout=30).json()
    sups = sups if isinstance(sups, list) else sups.get("suppliers", [])
    assert sups
    sid = sups[0]["id"]
    r = s.post(f"{BASE_URL}/api/supplier-purchases", json={"supplier_id": sid, "amount": 1,
               "bill_number": "TEST_DEL_API", "notes": "TEST_ throwaway"}, timeout=30)
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    d = s.delete(f"{BASE_URL}/api/supplier-purchases/{pid}", timeout=30)
    assert d.status_code == 200 and d.json()["ok"] is True
    d2 = s.delete(f"{BASE_URL}/api/supplier-purchases/{pid}", timeout=30)
    assert d2.status_code == 404
