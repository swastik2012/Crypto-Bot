from typing import Literal
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from backend.services.auth_service import (
    AUTH_COOKIE_NAME,
    auth_service,
    require_authenticated_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])


class FirebaseLoginRequest(BaseModel):
    id_token: str
    login_type: Literal["admin", "viewer"] = "viewer"


@router.get("/config")
async def get_auth_config():
    """
    Returns public Firebase Web SDK configuration parameters (never any secrets).
    """
    return auth_service.get_firebase_client_config()


@router.post("/firebase-login")
async def firebase_google_login(req: FirebaseLoginRequest, response: Response):
    """
    Verifies a Firebase Google ID token, enforces Admin vs. Visitor role separation,
    and issues an HS256 session JWT (Bearer token + HttpOnly cookie).
    """
    result = auth_service.authenticate_firebase_login(
        id_token_str=req.id_token,
        login_type=req.login_type,
    )
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=result["access_token"],
        httponly=True,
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
async def logout(response: Response):
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "signed_out"}
