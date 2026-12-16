"""Reactions and comments on workout logs."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, CurrentUser
from app import models, schemas
from app.push import notify
from app.routers.profiles import require_profile

router = APIRouter(tags=["workout-social"])

EMOJI = {"fire": "\U0001F525", "strong": "\U0001F4AA", "clap": "\U0001F44F"}


def _workout_or_404(db: Session, workout_id: str) -> models.WorkoutLog:
    w = db.query(models.WorkoutLog).filter_by(id=workout_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Workout not found")
    return w


def _check_kind(kind: str):
    if kind not in models.REACTION_KINDS:
        raise HTTPException(status_code=422, detail=f"reaction must be one of {models.REACTION_KINDS}")


@router.put("/workouts/{workout_id}/reactions/{kind}", status_code=status.HTTP_204_NO_CONTENT)
def add_reaction(
    workout_id: str, kind: str, background: BackgroundTasks,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    me = require_profile(db, user.user_id)
    _check_kind(kind)
    w = _workout_or_404(db, workout_id)
    if db.query(models.WorkoutReaction).filter_by(workout_id=workout_id, user_id=user.user_id, kind=kind).first():
        return  # idempotent
    db.add(models.WorkoutReaction(workout_id=workout_id, user_id=user.user_id, kind=kind))
    db.commit()
    if w.user_id != user.user_id:
        background.add_task(
            notify, [w.user_id], f"{EMOJI[kind]} {me.display_name}",
            f"reacted to your {w.body_part} workout", f"/workouts/{workout_id}",
        )


@router.delete("/workouts/{workout_id}/reactions/{kind}", status_code=status.HTTP_204_NO_CONTENT)
def remove_reaction(
    workout_id: str, kind: str,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    _check_kind(kind)
    _workout_or_404(db, workout_id)
    r = db.query(models.WorkoutReaction).filter_by(workout_id=workout_id, user_id=user.user_id, kind=kind).first()
    if r:
        db.delete(r)
        db.commit()


def _comment_out(c: models.WorkoutComment, p: models.Profile) -> schemas.WorkoutCommentOut:
    return schemas.WorkoutCommentOut(
        id=c.id, workout_id=c.workout_id, user_id=c.user_id, username=p.username,
        display_name=p.display_name, avatar_url=p.avatar_url, body=c.body, created_at=c.created_at,
    )


@router.get("/workouts/{workout_id}/comments", response_model=list[schemas.WorkoutCommentOut])
def list_comments(
    workout_id: str,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    _workout_or_404(db, workout_id)
    rows = (
        db.query(models.WorkoutComment, models.Profile)
        .join(models.Profile, models.Profile.id == models.WorkoutComment.user_id)
        .filter(models.WorkoutComment.workout_id == workout_id)
        .order_by(models.WorkoutComment.created_at)
        .all()
    )
    return [_comment_out(c, p) for c, p in rows]


@router.post("/workouts/{workout_id}/comments", response_model=schemas.WorkoutCommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    workout_id: str, payload: schemas.WorkoutCommentCreate, background: BackgroundTasks,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    me = require_profile(db, user.user_id)
    w = _workout_or_404(db, workout_id)
    c = models.WorkoutComment(workout_id=workout_id, user_id=user.user_id, body=payload.body.strip())
    db.add(c)
    db.commit()
    db.refresh(c)
    if w.user_id != user.user_id:
        background.add_task(
            notify, [w.user_id], f"{me.display_name} commented", payload.body.strip()[:100], f"/workouts/{workout_id}",
        )
    return _comment_out(c, me)


@router.delete("/workout-comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    comment_id: str,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    c = db.query(models.WorkoutComment).filter_by(id=comment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Comment not found")
    if c.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="You can only delete your own comments")
    db.delete(c)
    db.commit()
