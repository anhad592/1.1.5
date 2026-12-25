"""Login criterion: qa_tester / QaTemp#2026 logs in; wrong password is rejected."""
import httpx

BASE_URL = "http://localhost:8001"


def test_qa_tester_login_success():
    resp = httpx.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": "qa_tester", "password": "QaTemp#2026"},
        timeout=30,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data.get("token"), data
    assert data["user"]["username"] == "qa_tester"


def test_qa_tester_wrong_password_rejected():
    resp = httpx.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": "qa_tester", "password": "WrongPassword123"},
        timeout=30,
    )
    assert resp.status_code == 401, resp.text
    assert "detail" in resp.json()
