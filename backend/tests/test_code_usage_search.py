# Code Search Everywhere: GET /api/items/by-code/{code}/usage (read-only)
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": "qa_tester", "password": "qa12345"}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text}")
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


def test_requires_auth():
    r = requests.get(f"{BASE_URL}/api/items/by-code/JKSS22/usage", timeout=30)
    assert r.status_code in (401, 403)


def test_jkss22_usage(client):
    r = client.get(f"{BASE_URL}/api/items/by-code/JKSS22/usage", timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["item"]["product_code"] == "JKSS22"
    assert d["item"]["name"] == "SIDE STAND SPLENDOR (B)"
    assert "_id" not in d["item"]
    assert 30 <= len(d["parties"]) <= 60
    assert 100 <= d["slip_count"] <= 200
    assert d["slip_count"] == sum(len(p["slips"]) for p in d["parties"])
    qtys = [p["total_qty"] for p in d["parties"]]
    assert qtys == sorted(qtys, reverse=True)
    for p in d["parties"]:
        assert p["party"]
        assert abs(p["total_qty"] - sum(s["quantity"] for s in p["slips"])) < 1e-6
        for s in p["slips"]:
            assert isinstance(s["slip_no"], int)
            assert len(s["date"]) == 10
    for o in d["open_orders"]:
        assert o["status"] == "Pending"
        assert o["quantity"] > 0
    print(len(d["parties"]), d["slip_count"], len(d["open_orders"]))


def test_case_insensitive(client):
    a = client.get(f"{BASE_URL}/api/items/by-code/jkss22/usage", timeout=60).json()
    b = client.get(f"{BASE_URL}/api/items/by-code/JkSs22/usage", timeout=60).json()
    assert a["item"]["product_code"] == b["item"]["product_code"] == "JKSS22"
    assert a["slip_count"] == b["slip_count"]


def test_exact_not_prefix(client):
    r = client.get(f"{BASE_URL}/api/items/by-code/JKSS2/usage", timeout=30)
    # JKSS2 is a prefix; must either be its own SKU or 404 — never JKSS22
    if r.status_code == 200:
        assert r.json()["item"]["product_code"].upper() == "JKSS2"
    else:
        assert r.status_code == 404


def test_unknown_code_404(client):
    r = client.get(f"{BASE_URL}/api/items/by-code/zzqq999/usage", timeout=30)
    assert r.status_code == 404
    assert r.json()["detail"] == "No SKU has product code ZZQQ999"


def test_regex_chars_safe(client):
    r = client.get(f"{BASE_URL}/api/items/by-code/.*/usage", timeout=30)
    assert r.status_code == 404


def test_slip_lookup_matches(client):
    d = client.get(f"{BASE_URL}/api/items/by-code/JKSS22/usage", timeout=60).json()
    p = d["parties"][0]
    s = p["slips"][0]
    r = client.get(f"{BASE_URL}/api/dispatches/by-slip/{s['slip_no']}", timeout=30)
    assert r.status_code == 200
    j = r.json()
    assert j["dispatch"]["customer_id"] == p["customer_id"]
    assert any(it.get("item_id") == d["item"]["id"] for it in j["dispatch"]["items"])


def test_codes_map(client):
    r = client.get(f"{BASE_URL}/api/items/codes", timeout=30)
    assert r.status_code == 200
    assert "JKSS22" in r.json().values()
