from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, CurrentUser
from app import models, schemas
from app.push import notify
from app.routers.profiles import require_profile
from app.services import challenges as ch
from app.services.prs import build_sets
from app.services.serialize import workouts_out

router = APIRouter(prefix="/workouts", tags=["workouts"])


def derive_body_part(payload: schemas.WorkoutCreate) -> str:
    """The one-line label shown in feeds. Old clients send body_part directly."""
    if payload.body_part:
        return payload.body_part
    label = ", ".join(m.replace("_", " ") for m in payload.muscles)
    if payload.is_cardio:
        return f"{label} + cardio" if label else "cardio"
    return label


def _challenge_snapshot(db: Session, user_id: str, on: date) -> dict[str, dict[str, float]]:
    snap = {}
    for cid in ch.active_challenge_ids_for(db, user_id, on):
        c = db.query(models.Challenge).filter_by(id=cid).first()
        uids = [m.user_id for m in db.query(models.ChallengeMember).filter_by(challenge_id=cid, status="joined")]
        snap[cid] = ch.metric_values(db, c, uids)
    return snap


@router.post("", response_model=schemas.WorkoutOut, status_code=status.HTTP_201_CREATED)
def log_workout(
    payload: schemas.WorkoutCreate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    me = require_profile(db, user.user_id)  # must have a profile before logging
    logged_on = payload.logged_on or date.today()

    before = _challenge_snapshot(db, user.user_id, logged_on)

    workout = models.WorkoutLog(
        user_id=user.user_id,
        body_part=derive_body_part(payload),
        muscles=payload.muscles,
        is_cardio=payload.is_cardio,
        duration_minutes=payload.duration_minutes if (payload.is_cardio or payload.body_part) else None,
        calories=payload.calories if (payload.is_cardio or payload.body_part) else None,
        media=[m.model_dump() for m in payload.media],
        notes=payload.notes,
        logged_on=logged_on,
    )
    db.add(workout)
    db.flush()  # assigns workout.id

    # PR detection reads previous sets, so it runs before the new rows are added.
    set_rows = build_sets(db, user.user_id, workout.id, payload.sets)
    db.add_all(set_rows)
    db.commit()
    db.refresh(workout)

    # "Someone passed you" pushes for challenges this workout moved.
    for cid, old_vals in before.items():
        c = db.query(models.Challenge).filter_by(id=cid).first()
        new_vals = ch.metric_values(db, c, list(old_vals.keys()))
        overtaken = [
            uid for uid in old_vals
            if uid != user.user_id
            and old_vals[uid] > 0
            and old_vals[uid] >= old_vals[user.user_id]
            and new_vals[uid] < new_vals[user.user_id]
        ]
        if overtaken:
            background.add_task(
                notify, overtaken, "You got passed",
                f"{me.display_name} just passed you in \"{c.title}\"", f"/challenges/{cid}",
            )

    return workouts_out(db, [workout], user.user_id)[0]


@router.get("/me", response_model=list[schemas.WorkoutOut])
def list_my_workouts(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    rows = (
        db.query(models.WorkoutLog)
        .filter_by(user_id=user.user_id)
        .order_by(models.WorkoutLog.logged_on.desc(), models.WorkoutLog.created_at.desc())
        .all()
    )
    return workouts_out(db, rows, user.user_id)


@router.get("/last", response_model=schemas.WorkoutOut)
def last_workout(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    """Most recent non-rest-day workout - powers 'repeat last workout'."""
    w = (
        db.query(models.WorkoutLog)
        .filter(models.WorkoutLog.user_id == user.user_id, models.WorkoutLog.body_part != "rest day")
        .order_by(models.WorkoutLog.logged_on.desc(), models.WorkoutLog.created_at.desc())
        .first()
    )
    if not w:
        raise HTTPException(status_code=404, detail="No workouts logged yet")
    return workouts_out(db, [w], user.user_id)[0]


@router.get("/{workout_id}", response_model=schemas.FeedEntry)
def get_workout(
    workout_id: str,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    w = db.query(models.WorkoutLog).filter_by(id=workout_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Workout not found")
    p = db.query(models.Profile).filter_by(id=w.user_id).first()
    return schemas.FeedEntry(
        workout=workouts_out(db, [w], user.user_id)[0],
        username=p.username, display_name=p.display_name, avatar_url=p.avatar_url,
    )


@router.delete("/{workout_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workout(
    workout_id: str,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    workout = db.query(models.WorkoutLog).filter_by(id=workout_id).first()
    if not workout:
        raise HTTPException(status_code=404, detail="Workout not found")

    # Ownership check - being logged in isn't enough, it has to be YOUR log.
    if workout.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="You can only delete your own workout logs")

    for model in (models.ExerciseSet, models.WorkoutReaction, models.WorkoutComment):
        db.query(model).filter_by(workout_id=workout_id).delete()
    db.query(models.Post).filter_by(workout_id=workout_id).update({"workout_id": None})
    db.delete(workout)
    db.commit()
