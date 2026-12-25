# Slip item codes: /api/items/codes map + PDF renders [CODE] before item name
import os
import subprocess
import sys
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip().rstrip("/")


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "qa_tester", "password": "qa12345"}, timeout=30)
    if r.status_code != 200:
        pytest.skip("qa_tester login failed")
    return r.json()["token"]


def test_codes_requires_auth():
    r = requests.get(f"{BASE_URL}/api/items/codes", timeout=30)
    assert r.status_code in (401, 403)


def test_codes_map(token):
    r = requests.get(f"{BASE_URL}/api/items/codes", headers={"Authorization": f"Bearer {token}"}, timeout=30)
    assert r.status_code == 200
    d = r.json()
    assert isinstance(d, dict) and len(d) > 0
    assert all(isinstance(k, str) and isinstance(v, str) and v for k, v in d.items())
    # SIDE STAND SPLENDOR (B) on slip #1904
    assert d.get("479e2da9-289c-4c9f-8f48-f839004c718f") == "JKSS22"


def test_pdf_has_code_prefix(tmp_path):
    sys.path.insert(0, "/app/backend")
    import ledger_share as l
    pdf = l.render_slip_pdf({"slip_no": "T", "party": {"name": "X"}, "items": [
        {"item_name": "A & B", "item_code": "JK1", "quantity": 1},
        {"item_name": "NOCODE ITEM", "quantity": 1}]})
    p = tmp_path / "s.pdf"
    p.write_bytes(pdf)
    txt = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True).stdout
    assert "[JK1] A & B" in txt
    assert "NOCODE ITEM" in txt and "[] NOCODE" not in txt
