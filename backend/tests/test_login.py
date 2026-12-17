import httpx
import pytest

from app import models
from app.config import settings
from app.routers import login as login_router
from tests.conftest import TestingSessionLocal, USER_A


@pytest.fixture
def setup(client, monkeypatch):
    monkeypatch.setattr(settings, "supabase_anon_key", "anon")
    db = TestingSessionLocal()
    db.add(models.Profile(id=USER_A, username="410burhan", display_name="B"))
    db.commit()
    db.close()
    calls = []
    monkeypatch.setattr(login_router, "email_for_user_id", lambda db, uid: "b@example.com" if uid == USER_A else None)

    def fake_sign_in(email, password):
        calls.append((email, password))
        ok = email == "b@example.com" and password == "pw123456"
        return httpx.Response(200 if ok else 400, json={"access_token": "A", "refresh_token": "R"} if ok else {"msg": "bad"})

    monkeypatch.setattr(login_router, "password_sign_in", fake_sign_in)
    return calls


def test_username_login_resolves_email(client, setup):
    r = client.post("/auth/login", json={"identifier": "410Burhan", "password": "pw123456"})
    assert r.status_code == 200 and r.json() == {"access_token": "A", "refresh_token": "R"}
    assert setup == [("b@example.com", "pw123456")]


def test_at_prefix_and_email_login(client, setup):
    assert client.post("/auth/login", json={"identifier": "@410burhan", "password": "pw123456"}).status_code == 200
    r = client.post("/auth/login", json={"identifier": "b@example.com", "password": "pw123456"})
    assert r.status_code == 200


def test_wrong_password_and_unknown_user_look_identical(client, setup):
    a = client.post("/auth/login", json={"identifier": "410burhan", "password": "nope"})
    b = client.post("/auth/login", json={"identifier": "ghost", "password": "pw123456"})
    assert a.status_code == b.status_code == 400
    assert a.json() == b.json() == {"detail": "Invalid login credentials"}


def test_disabled_without_anon_key(client, monkeypatch):
    monkeypatch.setattr(settings, "supabase_anon_key", "")
    assert client.post("/auth/login", json={"identifier": "x", "password": "y"}).status_code == 503
