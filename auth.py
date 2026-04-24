import os
import time
from typing import Optional

from fastapi import HTTPException, Security, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
JWT_SECRET       = os.getenv("JWT_SECRET", "dev-secret-change-in-production")
JWT_ALGORITHM    = "HS256"
JWT_EXPIRE_SECS  = int(os.getenv("JWT_EXPIRE_HOURS", "8")) * 3600
AUTH_ENABLED     = os.getenv("AUTH_ENABLED", "true").lower() == "true"

_bearer = HTTPBearer(auto_error=False)


def verify_google_token(credential: str) -> dict:
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=500,
            detail="GOOGLE_CLIENT_ID is not configured on the server. Set it as an environment variable.",
        )
    try:
        from google.oauth2 import id_token
        from google.auth.transport import requests as google_requests
        info = id_token.verify_oauth2_token(
            credential, google_requests.Request(), GOOGLE_CLIENT_ID
        )
        return info
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid Google token: {exc}")


def create_session_jwt(user_info: dict) -> str:
    payload = {
        "sub":     user_info["sub"],
        "email":   user_info.get("email", ""),
        "name":    user_info.get("name", ""),
        "picture": user_info.get("picture", ""),
        "exp":     int(time.time()) + JWT_EXPIRE_SECS,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _decode_jwt(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid or expired session: {exc}")


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(_bearer),
    token: Optional[str] = Query(default=None),  # fallback for EventSource (no custom headers)
) -> Optional[dict]:
    if not AUTH_ENABLED:
        return None  # open access when auth is disabled

    raw = None
    if credentials:
        raw = credentials.credentials
    elif token:
        raw = token

    if not raw:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")

    return _decode_jwt(raw)
