# SKU delete-protection (links), product-delete links, missing-linked restore banner endpoint,
# product code (required/unique/uppercase/search) — uses throwaway QA TEMP product/SKU only.
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
LINKED_SKU = "479e2da9-289c-4c9f-8f48-f839004c718f"  # SIDE STAND SPLENDOR (B)


@pytest.fixture(scope="module")
def s():
    ss = requests.Session()
    r = ss.post(f"{BASE_URL}/api/auth/login", json={"email": "qa_tester", "password": "qa12345"}, timeout=30)
    if r.status_code != 200 or not r.json().get("token"):
        pytest.skip(f"login failed {r.status_code} {r.text[:200]}")
    ss.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return ss


@pytest.fixture(scope="module")
def temp(s):
    """Create QA TEMP PRODUCT; cleanup at end by id."""
    name = f"QA TEMP PRODUCT {uuid.uuid4().hex[:5]}"
    r = s.post(f"{BASE_URL}/api/products", json={"name": name, "min_per_bag": 1, "max_per_bag": 10})
    assert r.status_code in (200, 201), r.text
    p = r.json()
    ctx = {"product": p, "items": []}
    yield ctx
    for iid in ctx["items"]:
        s.delete(f"{BASE_URL}/api/items/{iid}")
    s.delete(f"{BASE_URL}/api/products/{p['id']}")


# --- links / delete protection on real linked SKU (read-only + blocked delete)
def test_item_links_linked_sku(s):
    r = s.get(f"{BASE_URL}/api/items/{LINKED_SKU}/links")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["linked"] is True
    assert len(d["dispatches"]) > 0
    assert {"slip_no", "party", "date"} <= set(d["dispatches"][0].keys())
    assert isinstance(d["orders"], list) and isinstance(d["price_lists"], list)


def test_delete_linked_sku_blocked(s):
    r = s.delete(f"{BASE_URL}/api/items/{LINKED_SKU}")
    assert r.status_code == 400, r.text
    assert "Cannot delete: used on" in r.json()["detail"]
    assert s.get(f"{BASE_URL}/api/items/{LINKED_SKU}").status_code == 200


def test_item_links_404(s):
    assert s.get(f"{BASE_URL}/api/items/nonexistent-xyz/links").status_code == 404


def test_product_links_engine_plate(s):
    prods = s.get(f"{BASE_URL}/api/products").json()
    ep = next((p for p in prods if p["name"].strip().lower() == "engine plate"), None)
    if not ep:
        pytest.skip("Engine Plate not found")
    r = s.get(f"{BASE_URL}/api/products/{ep['id']}/links")
    assert r.status_code == 200
    d = r.json()
    assert len(d["skus"]) > 0
    assert "dispatches" in d and "linked" in d
    r2 = s.delete(f"{BASE_URL}/api/products/{ep['id']}")
    assert r2.status_code == 400


def test_missing_linked_empty(s):
    r = s.get(f"{BASE_URL}/api/products/missing-linked", timeout=60)
    assert r.status_code == 200
    assert r.json()["items"] == []


def test_restore_missing_noop_for_unknown(s):
    r = s.post(f"{BASE_URL}/api/products/restore-missing", json={"item_ids": ["nonexistent-xyz"]})
    assert r.status_code == 200
    assert r.json()["restored"] == []


# --- product code
def test_create_item_without_code_400(s, temp):
    r = s.post(f"{BASE_URL}/api/items", json={"name": "QA TEMP SKU NOCODE", "product_id": temp["product"]["id"]})
    assert r.status_code == 400
    assert r.json()["detail"] == "Product code is required"
    r = s.post(f"{BASE_URL}/api/items", json={"name": "QA TEMP SKU NOCODE", "product_id": temp["product"]["id"], "product_code": "   "})
    assert r.status_code == 400


def test_create_item_with_code_uppercase(s, temp):
    code = f"qa-temp-{uuid.uuid4().hex[:4]}"
    r = s.post(f"{BASE_URL}/api/items", json={"name": "QA TEMP SKU", "product_id": temp["product"]["id"], "product_code": f" {code} "})
    assert r.status_code == 200, r.text
    it = r.json()
    temp["items"].append(it["id"])
    temp["code"] = code.upper()
    assert it["product_code"] == code.upper()
    g = s.get(f"{BASE_URL}/api/items/{it['id']}").json()
    assert g["product_code"] == code.upper()


def test_duplicate_code_400(s, temp):
    r = s.post(f"{BASE_URL}/api/items", json={"name": "QA TEMP SKU 2", "product_id": temp["product"]["id"], "product_code": temp["code"].lower()})
    assert r.status_code == 400
    assert "already used by" in r.json()["detail"]


def test_search_by_exact_code(s, temp):
    r = s.get(f"{BASE_URL}/api/items/search", params={"q": temp["code"].lower()})
    assert r.status_code == 200
    assert r.json()[0]["id"] == temp["items"][0]


def test_update_code(s, temp):
    iid = temp["items"][0]
    new = temp["code"] + "X"
    r = s.patch(f"{BASE_URL}/api/items/{iid}", json={"product_code": new.lower()})
    assert r.status_code == 200, r.text
    assert s.get(f"{BASE_URL}/api/items/{iid}").json()["product_code"] == new
    # same code on self is allowed (exclude_id)
    assert s.patch(f"{BASE_URL}/api/items/{iid}", json={"product_code": new}).status_code == 200
    temp["code"] = new


def test_unlinked_sku_links_and_delete(s, temp):
    iid = temp["items"][0]
    d = s.get(f"{BASE_URL}/api/items/{iid}/links").json()
    assert d["linked"] is False and d["dispatches"] == []
    r = s.delete(f"{BASE_URL}/api/items/{iid}")
    assert r.status_code == 200
    temp["items"].remove(iid)
    assert s.get(f"{BASE_URL}/api/items/{iid}").status_code == 404


def test_delete_empty_product(s, temp):
    pid = temp["product"]["id"]
    d = s.get(f"{BASE_URL}/api/products/{pid}/links").json()
    assert d["skus"] == []
    assert s.delete(f"{BASE_URL}/api/products/{pid}").status_code == 200
