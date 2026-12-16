import hmac
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.auth import get_current_user, CurrentUser
from app import models, schemas
from app.push import notify, push_enabled
from app.routers.profiles import require_profile
from app.services.challenges import challenge_state, standings
from app.services.stats import user_stats

router = APIRouter(tags=["push"])


@router.get("/push/public-key")
def public_key():
    return {"enabled": push_enabled(), "public_key": settings.vapid_public_key or None}


@router.post("/push/subscribe", status_code=status.HTTP_204_NO_CONTENT)
def subscribe(
    payload: schemas.PushSubscribe,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    require_profile(db, user.user_id)
    sub = db.query(models.PushSubscription).filter_by(endpoint=payload.endpoint).first()
    if sub:  # same device re-subscribing (maybe after switching accounts)
        sub.user_id, sub.p256dh, sub.auth = user.user_id, payload.keys.p256dh, payload.keys.auth
    else:
        db.add(models.PushSubscription(
            user_id=user.user_id, endpoint=payload.endpoint,
            p256dh=payload.keys.p256dh, auth=payload.keys.auth,
        ))
    db.commit()


@router.post("/push/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe(
    payload: schemas.PushUnsubscribe,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    db.query(models.PushSubscription).filter_by(endpoint=payload.endpoint, user_id=user.user_id).delete()
    db.commit()


def _local_today():
    return datetime.now(ZoneInfo(settings.app_timezone)).date()


@router.post("/cron/{job}")
def run_job(job: str, db: Session = Depends(get_db), x_cron_secret: str = Header(default="")):
    """Called on a schedule by GitHub Actions (see .github/workflows/cron.yml).
    Disabled unless CRON_SECRET is set."""
    if not settings.cron_secret:
        raise HTTPException(status_code=404, detail="Not found")
    if not hmac.compare_digest(x_cron_secret, settings.cron_secret):
        raise HTTPException(status_code=403, detail="Bad cron secret")

    today = _local_today()
    sent = 0

    if job == "streaks":
        # Evening nudge: anyone with a 2+ day streak who hasn't trained today.
        uids = {u for (u,) in db.query(models.PushSubscription.user_id).distinct()}
        for uid in uids:
            s = user_stats(db, uid, today, weeks=1)
            if s["day_streak"] >= 2 and not s["worked_out_today"]:
                notify([uid], "Keep your streak alive", f"You're on a {s['day_streak']}-day streak - log a workout tonight.", "/")
                sent += 1

    elif job == "challenges":
        # Morning after a challenge ends: announce the winner to everyone in it.
        yesterday = today - timedelta(days=1)
        for c in db.query(models.Challenge).filter_by(end_date=yesterday).all():
            st = standings(db, c)
            if not st or st[0]["value"] <= 0:
                continue
            winners = [s for s in st if s["rank"] == 1]
            names = " & ".join(w["display_name"] for w in winners)
            notify([s["user_id"] for s in st], f"\"{c.title}\" is over", f"{names} won. See the final standings.", f"/challenges/{c.id}")
            sent += 1
    else:
        raise HTTPException(status_code=404, detail="Unknown job")

    return {"job": job, "date": today.isoformat(), "notified": sent}
