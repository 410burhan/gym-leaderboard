"""Web push delivery. Everything here is best-effort: if push isn't
configured, or a send fails, the request that triggered it still succeeds."""
import json
import logging

from app.config import settings
from app.database import SessionLocal
from app import models

log = logging.getLogger("push")


def push_enabled() -> bool:
    return bool(settings.vapid_public_key and settings.vapid_private_key)


def notify(user_ids: list[str], title: str, body: str, url: str = "/") -> None:
    """Send a notification to every subscribed device of the given users.
    Opens its own DB session so it can run as a background task after the
    request's session has closed."""
    if not push_enabled() or not user_ids:
        return
    from pywebpush import webpush, WebPushException  # imported lazily so the app runs without it

    payload = json.dumps({"title": title, "body": body, "url": url})
    db = SessionLocal()
    try:
        subs = db.query(models.PushSubscription).filter(models.PushSubscription.user_id.in_(user_ids)).all()
        for sub in subs:
            try:
                webpush(
                    subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data=payload,
                    vapid_private_key=settings.vapid_private_key,
                    vapid_claims={"sub": settings.vapid_subject},
                    ttl=3600,
                )
            except WebPushException as e:
                status = getattr(e.response, "status_code", None)
                if status in (404, 410):  # subscription is gone - clean it up
                    db.delete(sub)
                    db.commit()
                else:
                    log.warning("push failed (%s): %s", status, e)
            except Exception as e:  # never let a bad endpoint break the caller
                log.warning("push error: %s", e)
    finally:
        db.close()
