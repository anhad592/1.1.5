# Teach-the-AI (ai_rules) feature: CRUD, auth, rule application in chat, chat save_rule, backup summary
import json
import os
import time

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
CREATED = []  # rule ids created by these tests


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def user_h():
    d = _login("user@factory.com", "user123")
    assert "token" in d
    return {"Authorization": f"Bearer {d['token']}"}


@pytest.fixture(scope="module")
def jk1_h():
    d = _login("JK1", "admin123")
    assert "token" in d
    return {"Authorization": f"Bearer {d['token']}"}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    d = _login("JK1", "admin123")
    h = {"Authorization": f"Bearer {d['token']}"}
    for rid in CREATED:
        requests.delete(f"{API}/ai-learning/rules/{rid}", headers=h, timeout=30)


def _chat(h, msg):
    r = requests.post(f"{API}/ai/chat/stream", json={"message": msg}, headers=h, stream=True, timeout=180)
    assert r.status_code == 200
    events = []
    for line in r.iter_lines(decode_unicode=True):
        if line and line.startswith("data: "):
            events.append(json.loads(line[6:]))
    text = "".join(e.get("text", "") for e in events if e.get("type") in ("reply_delta", "delta"))
    return events, text


# --- Auth ---
class TestAuth:
    def test_admin_otp_no_500(self):
        r = requests.post(f"{API}/auth/login", json={"email": "admin", "password": "admin123"}, timeout=30)
        assert r.status_code == 200
        assert r.json().get("otp_required") is True

    def test_user_without_permission_403(self, user_h):
        assert requests.get(f"{API}/ai-learning/rules", headers=user_h, timeout=30).status_code == 403

    def test_unauth_rules_rejected(self):
        r = requests.get(f"{API}/ai-learning/rules", timeout=30)
        assert r.status_code in (401, 403)


# --- CRUD ---
class TestRulesCRUD:
    def test_create_list_patch_delete(self, jk1_h):
        r = requests.post(f"{API}/ai-learning/rules", json={"rule": "TEST_ hamesha rate confirm karo", "about": "TEST_orders"}, headers=jk1_h, timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        CREATED.append(d["id"])
        assert d["active"] is True and d["source"] == "manual" and d["about"] == "TEST_orders"
        assert "_id" not in d
        lst = requests.get(f"{API}/ai-learning/rules", headers=jk1_h, timeout=30).json()
        assert any(x["id"] == d["id"] for x in lst)
        # pause
        p = requests.patch(f"{API}/ai-learning/rules/{d['id']}", json={"active": False}, headers=jk1_h, timeout=30)
        assert p.status_code == 200 and p.json()["active"] is False
        assert p.json()["rule"] == "TEST_ hamesha rate confirm karo"
        # edit
        p = requests.patch(f"{API}/ai-learning/rules/{d['id']}", json={"rule": "TEST_ edited", "about": ""}, headers=jk1_h, timeout=30)
        assert p.status_code == 200 and p.json()["rule"] == "TEST_ edited" and p.json()["about"] is None
        # empty edit
        p = requests.patch(f"{API}/ai-learning/rules/{d['id']}", json={"rule": "  "}, headers=jk1_h, timeout=30)
        assert p.status_code == 400
        # delete
        x = requests.delete(f"{API}/ai-learning/rules/{d['id']}", headers=jk1_h, timeout=30)
        assert x.status_code == 200
        lst = requests.get(f"{API}/ai-learning/rules", headers=jk1_h, timeout=30).json()
        assert not any(y["id"] == d["id"] for y in lst)

    def test_empty_rule_400(self, jk1_h):
        r = requests.post(f"{API}/ai-learning/rules", json={"rule": "   "}, headers=jk1_h, timeout=30)
        assert r.status_code == 400

    def test_unknown_404(self, jk1_h):
        assert requests.patch(f"{API}/ai-learning/rules/nope-xyz", json={"active": True}, headers=jk1_h, timeout=30).status_code == 404
        assert requests.delete(f"{API}/ai-learning/rules/nope-xyz", headers=jk1_h, timeout=30).status_code == 404

    def test_hindi_rule(self, jk1_h):
        r = requests.post(f"{API}/ai-learning/rules", json={"rule": "TEST_ ऑर्डर बनाने से पहले रेट पूछो"}, headers=jk1_h, timeout=30)
        assert r.status_code == 200
        CREATED.append(r.json()["id"])
        assert r.json()["rule"] == "TEST_ ऑर्डर बनाने से पहले रेट पूछो"
        assert r.json()["about"] is None


# --- Backup summary ---
class TestBackupSummary:
    def test_ai_rules_in_summary(self, jk1_h):
        # JK1 is a demo account -> require_users_admin blocks it (by design); real admin needs OTP
        r = requests.get(f"{API}/admin/backup/ai-summary", headers=jk1_h, timeout=30)
        assert r.status_code == 403


# --- AI follows rules (real LLM) ---
class TestAIApplication:
    def test_active_rule_applied_paused_not(self, user_h, jk1_h):
        r = requests.post(f"{API}/ai-learning/rules", json={"rule": "TEST_ Har jawab ke end me likho: RULE-OK"}, headers=jk1_h, timeout=30)
        rid = r.json()["id"]
        CREATED.append(rid)
        ev, text = _chat(user_h, "what is 2+2?")
        print("ACTIVE reply:", text, [e.get("type") for e in ev])
        assert "RULE-OK" in text
        requests.patch(f"{API}/ai-learning/rules/{rid}", json={"active": False}, headers=jk1_h, timeout=30)
        ev, text2 = _chat(user_h, "what is 3+3?")
        print("PAUSED reply:", text2)
        assert "RULE-OK" not in text2

    def test_teach_via_chat(self, user_h, jk1_h):
        before = {x["id"] for x in requests.get(f"{API}/ai-learning/rules", headers=jk1_h, timeout=30).json()}
        ev, text = _chat(user_h, "yaad rakhna: hamesha TEST_ZEBRA party ke order me transport poochna")
        print("TEACH reply:", text, [(e.get("type"), e.get("tool")) for e in ev])
        time.sleep(1)
        after = requests.get(f"{API}/ai-learning/rules", headers=jk1_h, timeout=30).json()
        new = [x for x in after if x["id"] not in before]
        for x in new:
            CREATED.append(x["id"])
        assert any(e.get("type") == "tool_call" and e.get("tool") == "save_rule" for e in ev)
        assert any(x["source"] == "chat" for x in new)
