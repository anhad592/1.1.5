# Price list Excel export/import with Product Code column (iteration 5)
import io
import os
import pytest
import requests
from openpyxl import Workbook, load_workbook

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
QA_CODES = ["QA-T1", "QA-T2", "QA-DUP"]


@pytest.fixture(scope="module")
def s():
    ss = requests.Session()
    r = ss.post(f"{BASE_URL}/api/auth/login", json={"email": "qa_tester", "password": "qa12345"})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text[:200]}")
    ss.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return ss


@pytest.fixture(scope="module")
def pl(s):
    r = s.post(f"{BASE_URL}/api/price-lists", json={"name": "TEST_QA PL CODES"})
    assert r.status_code in (200, 201), r.text
    plid = r.json()["id"]
    yield plid
    s.delete(f"{BASE_URL}/api/price-lists/{plid}")
    from pymongo import MongoClient
    MongoClient("mongodb://localhost:27017").test_database.items.update_many(
        {"product_code": {"$in": QA_CODES}}, {"$unset": {"product_code": ""}})


def _xlsx(rows):
    wb = Workbook(); ws = wb.active
    for r in rows:
        ws.append(r)
    b = io.BytesIO(); wb.save(b); b.seek(0)
    return b


def _upload(s, plid, buf):
    return s.post(f"{BASE_URL}/api/price-lists/{plid}/import",
                  files={"file": ("p.xlsx", buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


def _names(s, plid):
    r = s.get(f"{BASE_URL}/api/price-lists/{plid}/export")
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    return [list(x) for x in ws.iter_rows(values_only=True)]


def test_export_headers(s, pl):
    rows = _names(s, pl)
    assert rows[0] == ["Item Name", "Product Code", "Price (Rs)"]
    assert len(rows) - 1 == 400


def test_import_codes_and_prices(s, pl):
    rows = _names(s, pl)
    a, b = rows[1][0], rows[2][0]
    r = _upload(s, pl, _xlsx([["Item Name", "Product Code", "Price (Rs)"], [a, "qa-t1", 11], [b, "QA-T2", 22]]))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["updated"] == 2 and d["codes_updated"] == 2 and d["unknown_count"] == 0
    rows2 = _names(s, pl)
    m = {x[0]: x for x in rows2[1:]}
    assert m[a][1] == "QA-T1" and m[a][2] == 11
    assert m[b][1] == "QA-T2" and m[b][2] == 22


def test_duplicate_code_warns_price_saved(s, pl):
    rows = _names(s, pl)
    c = rows[3][0]
    r = _upload(s, pl, _xlsx([["Item Name", "Product Code", "Price (Rs)"], [c, "QA-T1", 33]]))
    d = r.json()
    assert d["updated"] == 1 and d["codes_updated"] == 0 and d["unknown_count"] == 1
    assert "already used by" in d["unknown"][0]["reason"]
    m = {x[0]: x for x in _names(s, pl)[1:]}
    assert m[c][2] == 33 and (m[c][1] or "") == ""


def test_duplicate_within_same_file(s, pl):
    rows = _names(s, pl)
    d1, d2 = rows[4][0], rows[5][0]
    d = _upload(s, pl, _xlsx([["Item Name", "Product Code", "Price"], [d1, "QA-DUP", 1], [d2, "QA-DUP", 2]])).json()
    assert d["updated"] == 2 and d["codes_updated"] == 1 and d["unknown_count"] == 1


def test_old_two_column_with_header(s, pl):
    rows = _names(s, pl)
    e = rows[6][0]
    d = _upload(s, pl, _xlsx([["Item Name", "Price"], [e, 44]])).json()
    assert d["updated"] == 1 and d["codes_updated"] == 0
    m = {x[0]: x for x in _names(s, pl)[1:]}
    assert m[e][2] == 44


def test_old_two_column_no_header(s, pl):
    rows = _names(s, pl)
    e = rows[7][0]
    d = _upload(s, pl, _xlsx([[e, 55]])).json()
    assert d["updated"] == 1
    m = {x[0]: x for x in _names(s, pl)[1:]}
    assert m[e][2] == 55
