from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, CurrentUser
from app import models, schemas
from app.push import notify
from app.routers.profiles import require_profile

router = APIRouter(prefix="/checkins", tags=["checkins"])

CHECKIN_HOURS = 3  # a check-in expires on its own so nobody is "at the gym" all day


def _active_filter():
    cutoff = datetime.utcnow() - timedelta(hours=CHECKIN_HOURS)
    return (models.CheckIn.ended_at.is_(None), models.CheckIn.started_at >= cutoff)


def _out(c: models.CheckIn, p: models.Profile) -> schemas.CheckInOut:
    return schemas.CheckInOut(
        id=c.id, user_id=c.user_id, username=p.username, display_name=p.display_name,
        avatar_url=p.avatar_url, gym_name=c.gym_name, started_at=c.started_at,
    )


@router.post("", response_model=schemas.CheckInOut, status_code=status.HTTP_201_CREATED)
def check_in(
    payload: schemas.CheckInCreate, background: BackgroundTasks,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    me = require_profile(db, user.user_id)
    now = datetime.utcnow()
    for old in db.query(models.CheckIn).filter(models.CheckIn.user_id == user.user_id, models.CheckIn.ended_at.is_(None)):
        old.ended_at = now
    c = models.CheckIn(user_id=user.user_id, gym_name=(payload.gym_name or "").strip() or None)
    db.add(c)
    db.commit()
    db.refresh(c)

    # People who follow me are the ones who see me in their feed.
    follower_ids = [f for (f,) in db.query(models.Follow.follower_id).filter_by(followed_id=user.user_id)]
    where = f" at {c.gym_name}" if c.gym_name else ""
    background.add_task(notify, follower_ids, "Working out now", f"{me.display_name} is at the gym{where}", "/")
    return _out(c, me)


@router.delete("/active", status_code=status.HTTP_204_NO_CONTENT)
def check_out(db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    now = datetime.utcnow()
    for c in db.query(models.CheckIn).filter(models.CheckIn.user_id == user.user_id, models.CheckIn.ended_at.is_(None)):
        c.ended_at = now
    db.commit()


@router.get("/active", response_model=list[schemas.CheckInOut])
def active_checkins(db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    """Me plus everyone I follow who is checked in right now."""
    followed = db.query(models.Follow.followed_id).filter_by(follower_id=user.user_id)
    rows = (
        db.query(models.CheckIn, models.Profile)
        .join(models.Profile, models.Profile.id == models.CheckIn.user_id)
        .filter(*_active_filter(), (models.CheckIn.user_id.in_(followed)) | (models.CheckIn.user_id == user.user_id))
        .order_by(models.CheckIn.started_at.desc())
        .all()
    )
    return [_out(c, p) for c, p in rows]
