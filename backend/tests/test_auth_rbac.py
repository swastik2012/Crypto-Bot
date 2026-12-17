import sys
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.main import app
from backend.services.auth_service import auth_service


client = TestClient(app)


def test_unauthenticated_endpoints_require_login():
    # Public health and auth config remain accessible
    assert client.get("/health").status_code == 200
    assert client.get("/api/auth/config").status_code == 200

    # Protected read & write routes reject unauthenticated callers
    for method, path in [
        ("GET", "/api/auth/me"),
        ("GET", "/api/paper-trading/state"),
        ("GET", "/api/auto-trader/status"),
        ("GET", "/api/learning/summary"),
        ("POST", "/api/paper-trading/reset"),
        ("POST", "/api/paper-trading/close"),
        ("POST", "/api/auto-trader/toggle"),
        ("POST", "/api/telemetry/clear"),
    ]:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"Expected 401 for {method} {path}, got {resp.status_code}"


def test_separate_admin_and_visitor_google_logins():
    with patch.object(auth_service, "verify_firebase_id_token") as mock_verify:
        # 1. Non-admin email blocked from Admin Login (403)
        mock_verify.return_value = {
            "user_id": "uid_visitor_1",
            "email": "random.visitor@gmail.com",
            "email_verified": True,
            "name": "Random Visitor",
        }
        r_denied = client.post(
            "/api/auth/firebase-login",
            json={"id_token": "fake_id_token_1234567890", "login_type": "admin"},
        )
        assert r_denied.status_code == 403
        assert "not on the Admin allowlist" in r_denied.json()["detail"]

        # 2. Non-admin email succeeds on Visitor Login -> read-only role='viewer'
        r_visitor = client.post(
            "/api/auth/firebase-login",
            json={"id_token": "fake_id_token_1234567890", "login_type": "viewer"},
        )
        assert r_visitor.status_code == 200
        visitor_data = r_visitor.json()
        assert visitor_data["user"]["role"] == "viewer"
        assert visitor_data["user"]["is_admin"] is False
        visitor_token = visitor_data["access_token"]

        # 3. Allowlisted admin email succeeds on Admin Login -> role='admin'
        mock_verify.return_value = {
            "user_id": "uid_admin_1",
            "email": "swastikjuneja2012@gmail.com",
            "email_verified": True,
            "name": "Swastik",
        }
        r_admin = client.post(
            "/api/auth/firebase-login",
            json={"id_token": "fake_admin_token_1234567890", "login_type": "admin"},
        )
        assert r_admin.status_code == 200
        admin_data = r_admin.json()
        assert admin_data["user"]["role"] == "admin"
        assert admin_data["user"]["is_admin"] is True
        admin_token = admin_data["access_token"]

        # 4. Admin intentionally using Visitor Login gets read-only 'viewer' role
        r_admin_preview = client.post(
            "/api/auth/firebase-login",
            json={"id_token": "fake_admin_token_1234567890", "login_type": "viewer"},
        )
        assert r_admin_preview.status_code == 200
        assert r_admin_preview.json()["user"]["role"] == "viewer"
        assert r_admin_preview.json()["user"]["is_admin"] is False

    # Verify /api/auth/me reflects roles accurately
    v_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {visitor_token}"})
    assert v_me.status_code == 200 and v_me.json()["user"]["role"] == "viewer"

    a_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {admin_token}"})
    assert a_me.status_code == 200 and a_me.json()["user"]["role"] == "admin"


def test_visitor_readonly_enforcement_blocks_mutations():
    visitor_token = auth_service.issue_session_token(
        {"user_id": "v1", "email": "viewer@example.com", "name": "Viewer"},
        role="viewer",
    )
    headers = {"Authorization": f"Bearer {visitor_token}"}

    # Visitor CAN view state, learning summary, and status
    assert client.get("/api/paper-trading/state", headers=headers).status_code == 200
    assert client.get("/api/learning/summary", headers=headers).status_code == 200
    assert client.get("/api/auto-trader/status", headers=headers).status_code == 200

    # Visitor CANNOT execute trades, close positions, reset DB, toggle auto-trader, or clear logs
    blocked_calls = [
        ("POST", "/api/paper-trading/reset", None),
        ("POST", "/api/paper-trading/initialize", {"initial_balance": 5000}),
        ("POST", "/api/paper-trading/order", {"symbol": "BTC/USDT", "side": "LONG", "size_usd": 500, "leverage": 3}),
        ("POST", "/api/paper-trading/close", {"position_id": "pos_123"}),
        ("POST", "/api/auto-trader/toggle", None),
        ("POST", "/api/auto-trader/trigger-now", None),
        ("POST", "/api/auto-trader/reset-timer", None),
        ("POST", "/api/telemetry/clear", None),
        ("POST", "/api/learning/train-offline-model", None),
        ("POST", "/api/learning/audit-all", None),
        ("POST", "/api/analyze-and-trade", {"symbol": "BTC/USDT", "timeframe": "1H"}),
    ]
    for method, path, body in blocked_calls:
        resp = client.request(method, path, headers=headers, json=body)
        assert resp.status_code == 403, f"Visitor must get 403 on {method} {path}, got {resp.status_code}"

    # Tampered token must fail with 401
    bad_resp = client.get("/api/paper-trading/state", headers={"Authorization": f"Bearer {visitor_token}tampered"})
    assert bad_resp.status_code == 401


def test_telemetry_admin_only_and_security_headers_and_revocation():
    visitor_token = auth_service.issue_session_token(
        {"user_id": "v2", "email": "visitor2@example.com", "name": "Visitor2"},
        role="viewer",
    )
    admin_token = auth_service.issue_session_token(
        {"user_id": "a1", "email": "swastikjuneja2012@gmail.com", "name": "Admin"},
        role="admin",
    )

    # Telemetry contains prompts/endpoints -> blocked for Visitors (403), allowed for Admin (200)
    assert client.get("/api/telemetry/logs", headers={"Authorization": f"Bearer {visitor_token}"}).status_code == 403
    assert client.get("/api/telemetry/summary", headers={"Authorization": f"Bearer {visitor_token}"}).status_code == 403
    adm_tel = client.get("/api/telemetry/logs", headers={"Authorization": f"Bearer {admin_token}"})
    assert adm_tel.status_code == 200
    assert adm_tel.headers.get("x-content-type-options") == "nosniff"
    assert adm_tel.headers.get("x-frame-options") == "SAMEORIGIN"

    # Logout revokes token jti immediately on server
    assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 200
    assert client.get("/api/telemetry/logs", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 401


def test_input_bounds_and_screenshot_decompression_guard():
    admin_token = auth_service.issue_session_token(
        {"user_id": "a2", "email": "swastikjuneja2012@gmail.com", "name": "Admin"},
        role="admin",
    )
    headers = {"Authorization": f"Bearer {admin_token}"}
    assert client.post("/api/paper-trading/close", headers=headers, json={"position_id": "pos_1", "exit_price": -10}).status_code == 422

    from backend.services.screenshot_processor import screenshot_processor
    huge_payload = "A" * 3_000_000
    ok, _ = screenshot_processor.validate_and_inspect(huge_payload)
    assert ok is False


def test_login_rate_limiter_enforced():
    auth_service._rate_buckets.clear()
    with patch.object(auth_service, "verify_firebase_id_token") as mock_verify:
        mock_verify.return_value = {
            "user_id": "v_rl",
            "email": "visitor@example.com",
            "email_verified": True,
            "name": "RL",
        }
        for _ in range(20):
            r = client.post("/api/auth/firebase-login", json={"id_token": "x" * 24, "login_type": "viewer"})
            assert r.status_code == 200
        blocked = client.post("/api/auth/firebase-login", json={"id_token": "x" * 24, "login_type": "viewer"})
        assert blocked.status_code == 429
    auth_service._rate_buckets.clear()
