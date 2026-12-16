from app.config import settings


def _p(c):
    c.post("/profiles", json={"username": "burhan", "display_name": "B"})


def test_push_disabled_by_default(client):
    r = client.get("/push/public-key").json()
    assert r == {"enabled": False, "public_key": None}


def test_subscribe_upsert_and_unsubscribe(client, other_user_client):
    _p(client)
    other_user_client.post("/profiles", json={"username": "friend", "display_name": "F"})
    sub = {"endpoint": "https://push.example/abc", "keys": {"p256dh": "k", "auth": "a"}}
    assert client.post("/push/subscribe", json=sub).status_code == 204
    assert client.post("/push/subscribe", json=sub).status_code == 204  # same device again
    assert other_user_client.post("/push/subscribe", json=sub).status_code == 204  # device switched accounts

    from tests.conftest import TestingSessionLocal
    from app import models
    db = TestingSessionLocal()
    rows = db.query(models.PushSubscription).all()
    assert len(rows) == 1 and rows[0].user_id.startswith("2222")
    db.close()
    assert other_user_client.post("/push/unsubscribe", json={"endpoint": sub["endpoint"]}).status_code == 204


def test_cron_disabled_without_secret(client):
    assert client.post("/cron/streaks").status_code == 404


def test_cron_requires_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "s3cret")
    assert client.post("/cron/streaks").status_code == 403
    assert client.post("/cron/streaks", headers={"x-cron-secret": "nope"}).status_code == 403
    ok = client.post("/cron/streaks", headers={"x-cron-secret": "s3cret"})
    assert ok.status_code == 200 and ok.json()["notified"] == 0
    assert client.post("/cron/bogus", headers={"x-cron-secret": "s3cret"}).status_code == 404


def test_streak_job_nudges_only_users_with_subscription_and_streak(client, monkeypatch):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    monkeypatch.setattr(settings, "cron_secret", "s3cret")
    _p(client)
    today = datetime.now(ZoneInfo(settings.app_timezone)).date()
    for n in (1, 2, 3):
        client.post("/workouts", json={"muscles": ["abs"], "logged_on": (today - timedelta(days=n)).isoformat()})
    sent = []
    monkeypatch.setattr("app.routers.push.notify", lambda ids, *a, **k: sent.append(ids))
    h = {"x-cron-secret": "s3cret"}
    assert client.post("/cron/streaks", headers=h).json()["notified"] == 0  # no subscription yet
    client.post("/push/subscribe", json={"endpoint": "https://e/1", "keys": {"p256dh": "k", "auth": "a"}})
    assert client.post("/cron/streaks", headers=h).json()["notified"] == 1
    client.post("/workouts", json={"muscles": ["abs"], "logged_on": today.isoformat()})
    assert client.post("/cron/streaks", headers=h).json()["notified"] == 0  # trained today
    assert len(sent) == 1


def test_notify_sends_and_prunes_dead_subscriptions(monkeypatch):
    import sys, types
    from tests.conftest import TestingSessionLocal
    from app import models, push

    db = TestingSessionLocal()
    from app.database import Base
    from tests.conftest import engine
    Base.metadata.create_all(bind=engine)
    db.add(models.Profile(id="u1", username="u1", display_name="U1"))
    db.add(models.PushSubscription(user_id="u1", endpoint="https://ok", p256dh="k", auth="a"))
    db.add(models.PushSubscription(user_id="u1", endpoint="https://gone", p256dh="k", auth="a"))
    db.commit()
    db.close()

    calls = []

    class FakeResp:
        status_code = 410

    class FakeErr(Exception):
        response = FakeResp()

    def fake_webpush(subscription_info, data, **kw):
        calls.append(subscription_info["endpoint"])
        if subscription_info["endpoint"] == "https://gone":
            raise FakeErr()

    fake = types.SimpleNamespace(webpush=fake_webpush, WebPushException=FakeErr)
    monkeypatch.setitem(sys.modules, "pywebpush", fake)
    monkeypatch.setattr(push, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(push.settings, "vapid_public_key", "pub")
    monkeypatch.setattr(push.settings, "vapid_private_key", "priv")

    push.notify(["u1"], "Hi", "there", "/x")
    assert sorted(calls) == ["https://gone", "https://ok"]
    db = TestingSessionLocal()
    assert [s.endpoint for s in db.query(models.PushSubscription).all()] == ["https://ok"]
    db.close()


def test_key_generator_outputs_valid_pair():
    import subprocess, sys, base64
    out = subprocess.run([sys.executable, "-m", "app.push_keys"], capture_output=True, text=True, check=True,
                         env={**__import__("os").environ}).stdout.split()
    pub = dict(l.split("=", 1) for l in out)["VAPID_PUBLIC_KEY"]
    priv = dict(l.split("=", 1) for l in out)["VAPID_PRIVATE_KEY"]
    pad = lambda s: s + "=" * (-len(s) % 4)
    assert len(base64.urlsafe_b64decode(pad(pub))) == 65 and len(base64.urlsafe_b64decode(pad(priv))) == 32
