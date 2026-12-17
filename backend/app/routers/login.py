"""Sign in with a username OR an email.

Supabase only signs people in by email. For a username we look the email up
server-side and do the password sign-in ourselves, then hand the session back.
The email is never sent to the browser, and every failure returns the same
message so this can't be used to find out which usernames or emails exist.
"""
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.database import get_db

router = APIRouter(prefix="/auth", tags=["auth"])

BAD_LOGIN = "Invalid login credentials"


class LoginIn(BaseModel):
    identifier: str = Field(min_length=1, max_length=254)  # username or email
    password: str = Field(min_length=1, max_length=200)


def email_for_user_id(db: Session, user_id: str) -> str | None:
    """Supabase keeps emails in auth.users, which our DB role can read."""
    row = db.execute(text("select email from auth.users where id = :id"), {"id": user_id}).first()
    return row[0] if row else None


def password_sign_in(email: str, password: str) -> httpx.Response:
    return httpx.post(
        f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password",
        headers={"apikey": settings.supabase_anon_key},
        json={"email": email, "password": password},
        timeout=10,
    )


@router.post("/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    if not settings.supabase_anon_key:
        raise HTTPException(503, "Username sign-in isn't configured on the server")

    ident = payload.identifier.strip()
    email = ident
    if "@" not in ident or ident.startswith("@"):
        profile = db.query(models.Profile).filter(func.lower(models.Profile.username) == ident.lower().lstrip("@")).first()
        email = email_for_user_id(db, profile.id) if profile else None
        if not email:
            raise HTTPException(400, BAD_LOGIN)

    try:
        resp = password_sign_in(email, payload.password)
    except httpx.HTTPError:
        raise HTTPException(502, "Couldn't reach the sign-in service. Try again.")
    if resp.status_code != 200:
        raise HTTPException(400, BAD_LOGIN)
    data = resp.json()
    return {"access_token": data["access_token"], "refresh_token": data["refresh_token"]}
