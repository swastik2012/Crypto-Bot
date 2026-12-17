from typing import Literal, Optional
from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from pydantic import BaseModel, Field

from backend.services.auth_service import (
    AUTH_COOKIE_NAME,
    auth_service,
    extract_bearer_or_cookie_token,
    require_authenticated_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])


class FirebaseLoginRequest(BaseModel):
    id_token: str = Field(..., min_length=20, max_length=8192)
    login_type: Literal["admin", "viewer"] = "viewer"


def _is_https_request(request: Request) -> bool:
    fwd_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return fwd_proto == "https" or request.url.scheme == "https"


def _client_ip(request: Request) -> str:
    real_ip = (request.headers.get("x-real-ip") or "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


@router.get("/config")
async def get_auth_config():
    """
    Returns public Firebase Web SDK configuration parameters (never any secrets).
    """
    return auth_service.get_firebase_client_config()


@router.post("/firebase-login")
async def firebase_google_login(req: FirebaseLoginRequest, request: Request, response: Response):
    """
    Verifies a Firebase Google ID token, enforces Admin vs. Visitor role separation,
    and issues a revocable HS256 session JWT (Bearer token + HttpOnly cookie).
    """
    auth_service.check_rate_limit(f"auth_login:{_client_ip(request)}", max_requests=20, window_seconds=60)
    result = auth_service.authenticate_firebase_login(
        id_token_str=req.id_token,
        login_type=req.login_type,
    )
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=result["access_token"],
        httponly=True,
        secure=_is_https_request(request),
        samesite="lax",
        max_age=result["expires_in"],
        path="/",
    )
    return result


@router.get("/me")
async def get_current_auth_profile(user: dict = Depends(require_authenticated_user)):
    """Returns the authenticated user profile and assigned role ('admin' or 'viewer')."""
    return {
        "status": "authenticated",
        "user": {
            "uid": user.get("sub", ""),
            "email": user.get("email", ""),
            "name": user.get("name", ""),
            "picture": user.get("picture", ""),
            "role": user.get("role", "viewer"),
            "is_admin": bool(user.get("is_admin", False)),
        },
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    authorization: Optional[str] = Header(default=None),
    aether_session: Optional[str] = Cookie(default=None),
):
    token = extract_bearer_or_cookie_token(request, authorization=authorization, aether_session=aether_session)
    if token:
        auth_service.revoke_session_token(token)
    response.delete_cookie(
        key=AUTH_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=_is_https_request(request),
        samesite="lax",
    )
    return {"status": "signed_out"}
