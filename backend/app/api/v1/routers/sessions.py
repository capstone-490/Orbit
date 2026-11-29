# Substantial AI assistance used; verified with backend tests and live auth smoke test.
import os

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.auth_bridge import lookup_v1_advisor_id
from app.auth import create_access_token, get_current_advisor
from app.core.config import settings
from app.core.security.passwords import verify_password
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.db import get_connection

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/login")
def login(credentials: LoginRequest, response: Response):
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, password_hash FROM t_advisors WHERE lower(email) = lower(%s)",
                (str(credentials.email),),
            )
            advisor = cur.fetchone()
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc

    if advisor is None or not verify_password(credentials.password, advisor[1]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_access_token(advisor[0])

    response.set_cookie(
        key=settings.V1_SESSION_COOKIE_NAME,
        value=token,
        max_age=3600,
        httponly=True,
        secure=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
        samesite="lax",
        path="/",
    )
    return {
        "expires_in": 3600,
        "advisor": {"id": advisor[0], "email": str(credentials.email)},
    }


@router.get("/me")
def current_session(advisor: dict[str, int] = Depends(get_current_advisor)):
    return advisor


@router.post("/bridge")
async def bridge_v2_session(
    response: Response,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    advisor_id = await lookup_v1_advisor_id(principal.email)
    if advisor_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No matching v1 advisor account found.",
        )

    token = create_access_token(advisor_id)
    response.set_cookie(
        key=settings.V1_SESSION_COOKIE_NAME,
        value=token,
        max_age=3600,
        httponly=True,
        secure=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
        samesite="lax",
        path="/",
    )
    return {
        "expires_in": 3600,
        "advisor": {"id": advisor_id, "email": principal.email},
    }


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(settings.V1_SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(settings.V2_SESSION_COOKIE_NAME, path="/")
    return {"message": "Signed out."}
