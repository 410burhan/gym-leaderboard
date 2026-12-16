from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, CurrentUser
from app import models
from app.services.stats import user_stats

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/me")
def my_stats(
    today: date | None = Query(default=None, description="Caller's local date, so streaks follow their timezone"),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    return user_stats(db, user.user_id, today or date.today())


@router.get("/{username}")
def user_stats_by_name(
    username: str,
    today: date | None = Query(default=None),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    profile = db.query(models.Profile).filter_by(username=username.lower()).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return user_stats(db, profile.id, today or date.today())
