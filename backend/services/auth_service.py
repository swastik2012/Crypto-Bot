"""
Firebase Google Authentication & Role-Based Access Control (RBAC) Service.

Verifies Firebase Auth ID Tokens cryptographically via Google's public certs,
separates explicit Admin vs. Visitor login flows using an email allowlist
(`settings.ADMIN_EMAILS`), and issues signed HS256 session tokens checked by
FastAPI route dependencies.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Literal, Optional

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from backend.config import settings

AUTH_COOKIE_NAME = "aether_session"
AUTH_SECRET_FILE = Path(__file__).resolve().parent.parent / "data" / "auth_secret.json"
REVOKED_TOKENS_FILE = Path(__file__).resolve().parent.parent / "data" / "revoked_tokens.json"
TOKEN_TTL_SECONDS = 60 * 60 * 8  # 8 hours

RoleType = Literal["admin", "viewer"]


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(val: str) -> bytes:
    padding = "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode((val + padding).encode("ascii"))


class AuthService:
    """Manages Firebase token verification, admin allowlist enforcement, and session tokens."""

    def __init__(self) -> None:
        self._cached_secret: Optional[str] = None
        self._google_request = google_requests.Request()
        self._revoked_jtis: Dict[str, int] = self._load_revoked_tokens()
        self._rate_buckets: Dict[str, Deque[float]] = defaultdict(deque)

    @staticmethod
    def _load_revoked_tokens() -> Dict[str, int]:
        if not REVOKED_TOKENS_FILE.exists():
            return {}
        try:
            data = json.loads(REVOKED_TOKENS_FILE.read_text())
            now = int(time.time())
            if isinstance(data, dict):
                return {str(k): int(v) for k, v in data.items() if int(v) >= now}
        except Exception:
            pass
        return {}

    def _save_revoked_tokens(self) -> None:
        now = int(time.time())
        self._revoked_jtis = {k: v for k, v in self._revoked_jtis.items() if v >= now}
        try:
            REVOKED_TOKENS_FILE.parent.mkdir(parents=True, exist_ok=True)
            REVOKED_TOKENS_FILE.write_text(json.dumps(self._revoked_jtis))
            os.chmod(REVOKED_TOKENS_FILE, 0o600)
        except Exception:
            pass

    def check_rate_limit(self, key: str, max_requests: int = 20, window_seconds: int = 60) -> None:
        now = time.time()
        bucket = self._rate_buckets[key]
        while bucket and (now - bucket[0]) > window_seconds:
            bucket.popleft()
        if len(bucket) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many authentication attempts. Please wait a minute and try again.",
            )
        bucket.append(now)

    def _get_signing_secret(self) -> str:
        env_secret = (os.getenv("AUTH_SECRET_KEY") or getattr(settings, "AUTH_SECRET_KEY", "") or "").strip()
        if env_secret:
            return env_secret
        if self._cached_secret:
            return self._cached_secret

        AUTH_SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
        if AUTH_SECRET_FILE.exists():
            try:
                data = json.loads(AUTH_SECRET_FILE.read_text())
                if isinstance(data, dict) and data.get("secret"):
                    self._cached_secret = str(data["secret"])
                    return self._cached_secret
            except Exception:
                pass

        generated = secrets.token_urlsafe(48)
        AUTH_SECRET_FILE.write_text(json.dumps({"secret": generated}, indent=2))
        try:
            os.chmod(AUTH_SECRET_FILE, 0o600)
        except Exception:
            pass
        self._cached_secret = generated
        return generated

    @staticmethod
    def get_admin_emails() -> List[str]:
        raw = getattr(settings, "ADMIN_EMAILS", "") or os.getenv("ADMIN_EMAILS", "")
        emails = [e.strip().lower() for e in raw.split(",") if e.strip()]
        if not emails:
            return ["swastikjuneja2012@gmail.com"]
        return emails

    @classmethod
    def is_admin_email(cls, email: str) -> bool:
        return email.strip().lower() in cls.get_admin_emails()

    @staticmethod
    def get_firebase_client_config() -> Dict[str, Any]:
        cfg = {
            "apiKey": (getattr(settings, "FIREBASE_API_KEY", "") or os.getenv("FIREBASE_API_KEY", "")).strip(),
            "authDomain": (getattr(settings, "FIREBASE_AUTH_DOMAIN", "") or os.getenv("FIREBASE_AUTH_DOMAIN", "")).strip(),
            "projectId": (getattr(settings, "FIREBASE_PROJECT_ID", "") or os.getenv("FIREBASE_PROJECT_ID", "")).strip(),
            "storageBucket": (getattr(settings, "FIREBASE_STORAGE_BUCKET", "") or os.getenv("FIREBASE_STORAGE_BUCKET", "")).strip(),
            "messagingSenderId": (getattr(settings, "FIREBASE_MESSAGING_SENDER_ID", "") or os.getenv("FIREBASE_MESSAGING_SENDER_ID", "")).strip(),
            "appId": (getattr(settings, "FIREBASE_APP_ID", "") or os.getenv("FIREBASE_APP_ID", "")).strip(),
        }
        if not cfg["authDomain"] and cfg["projectId"]:
            cfg["authDomain"] = f"{cfg['projectId']}.firebaseapp.com"
        configured = bool(cfg["apiKey"] and cfg["projectId"] and cfg["appId"])
        return {
            "firebase_configured": configured,
            "firebase_config": {k: v for k, v in cfg.items() if v},
        }

    def verify_firebase_id_token(self, id_token_str: str) -> Dict[str, Any]:
        project_id = (getattr(settings, "FIREBASE_PROJECT_ID", "") or os.getenv("FIREBASE_PROJECT_ID", "")).strip()
        if not project_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Firebase Authentication is not configured yet on the server (missing FIREBASE_PROJECT_ID).",
            )
        if not id_token_str or not id_token_str.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing Firebase ID token.",
            )
        try:
            claims = google_id_token.verify_firebase_token(
                id_token_str.strip(),
                self._google_request,
                audience=project_id,
            )
        except Exception as exc:
            print(f"[AuthService] Firebase ID token verification failed: {type(exc).__name__}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired Google Firebase credential.",
            )

        if not claims or not claims.get("email"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Verified Google email not found in Firebase credential.",
            )
        if claims.get("email_verified") is not True:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Google account email must be verified to sign in.",
            )
        return claims

    def issue_session_token(self, user_claims: Dict[str, Any], role: RoleType) -> str:
        now = int(time.time())
        payload = {
            "jti": secrets.token_hex(16),
            "sub": str(user_claims.get("user_id") or user_claims.get("sub") or user_claims["email"]),
            "email": str(user_claims["email"]).strip().lower(),
            "name": str(user_claims.get("name") or user_claims["email"].split("@")[0]),
            "picture": str(user_claims.get("picture") or ""),
            "role": role,
            "is_admin": role == "admin",
            "iat": now,
            "exp": now + TOKEN_TTL_SECONDS,
        }
        header_b64 = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
        payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        sig = hmac.new(self._get_signing_secret().encode("utf-8"), signing_input, hashlib.sha256).digest()
        return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"

    def revoke_session_token(self, token: str) -> None:
        payload = self.verify_session_token(token)
        if not payload:
            return
        jti = payload.get("jti")
        exp = int(payload.get("exp") or (int(time.time()) + TOKEN_TTL_SECONDS))
        if jti:
            self._revoked_jtis[str(jti)] = exp
            self._save_revoked_tokens()

    def verify_session_token(self, token: str) -> Optional[Dict[str, Any]]:
        if not token or token.count(".") != 2:
            return None
        try:
            header_b64, payload_b64, sig_b64 = token.split(".")
            signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
            expected_sig = hmac.new(self._get_signing_secret().encode("utf-8"), signing_input, hashlib.sha256).digest()
            actual_sig = _b64url_decode(sig_b64)
            if not hmac.compare_digest(expected_sig, actual_sig):
                return None
            payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
            if int(payload.get("exp", 0)) < int(time.time()):
                return None
            jti = payload.get("jti")
            if jti and str(jti) in self._revoked_jtis:
                return None
            # Re-check admin allowlist if token claims admin role so revoked admins lose privilege immediately
            if payload.get("role") == "admin" and not self.is_admin_email(payload.get("email", "")):
                return None
            return payload
        except Exception:
            return None

    def authenticate_firebase_login(self, id_token_str: str, login_type: RoleType) -> Dict[str, Any]:
        claims = self.verify_firebase_id_token(id_token_str)
        email = str(claims["email"]).strip().lower()
        is_allowed_admin = self.is_admin_email(email)

        if login_type == "admin":
            if not is_allowed_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Access denied: {email} is not on the Admin allowlist. Please use Visitor Sign-In for read-only access.",
                )
            assigned_role: RoleType = "admin"
        else:
            # Explicit Visitor login always grants read-only viewer permissions
            assigned_role = "viewer"

        session_token = self.issue_session_token(claims, assigned_role)
        user_profile = {
            "uid": str(claims.get("user_id") or claims.get("sub") or ""),
            "email": email,
            "name": str(claims.get("name") or email.split("@")[0]),
            "picture": str(claims.get("picture") or ""),
            "role": assigned_role,
            "is_admin": assigned_role == "admin",
            "eligible_admin": is_allowed_admin,
        }
        return {
            "status": "success",
            "access_token": session_token,
            "token_type": "bearer",
            "expires_in": TOKEN_TTL_SECONDS,
            "user": user_profile,
        }


auth_service = AuthService()


def extract_bearer_or_cookie_token(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    aether_session: Optional[str] = Cookie(default=None),
) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    if aether_session:
        return aether_session.strip()
    return None


async def require_authenticated_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    aether_session: Optional[str] = Cookie(default=None),
) -> Dict[str, Any]:
    token = extract_bearer_or_cookie_token(request, authorization=authorization, aether_session=aether_session)
    user = auth_service.verify_session_token(token or "")
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in with Google to access the dashboard.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def require_admin(user: Dict[str, Any] = Depends(require_authenticated_user)) -> Dict[str, Any]:
    if user.get("role") != "admin" or not user.get("is_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required. Visitor accounts have read-only access and cannot place/close trades or reset the database.",
        )
    return user
