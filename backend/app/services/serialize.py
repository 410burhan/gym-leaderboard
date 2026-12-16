"""Builds WorkoutOut objects with sets, reactions and comment counts attached,
using a handful of batched queries (not one query per workout)."""
from collections import defaultdict

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models, schemas


def workouts_out(db: Session, workouts: list[models.WorkoutLog], viewer_id: str) -> list[schemas.WorkoutOut]:
    if not workouts:
        return []
    ids = [w.id for w in workouts]

    sets_by_workout: dict[str, list[models.ExerciseSet]] = defaultdict(list)
    for s in (
        db.query(models.ExerciseSet)
        .filter(models.ExerciseSet.workout_id.in_(ids))
        .order_by(models.ExerciseSet.exercise_key, models.ExerciseSet.set_number)
        .all()
    ):
        sets_by_workout[s.workout_id].append(s)

    counts: dict[str, dict[str, int]] = defaultdict(dict)
    for wid, kind, n in (
        db.query(models.WorkoutReaction.workout_id, models.WorkoutReaction.kind, func.count(models.WorkoutReaction.id))
        .filter(models.WorkoutReaction.workout_id.in_(ids))
        .group_by(models.WorkoutReaction.workout_id, models.WorkoutReaction.kind)
        .all()
    ):
        counts[wid][kind] = n

    mine: dict[str, list[str]] = defaultdict(list)
    for wid, kind in (
        db.query(models.WorkoutReaction.workout_id, models.WorkoutReaction.kind)
        .filter(models.WorkoutReaction.workout_id.in_(ids), models.WorkoutReaction.user_id == viewer_id)
        .all()
    ):
        mine[wid].append(kind)

    comment_counts = dict(
        db.query(models.WorkoutComment.workout_id, func.count(models.WorkoutComment.id))
        .filter(models.WorkoutComment.workout_id.in_(ids))
        .group_by(models.WorkoutComment.workout_id)
        .all()
    )

    out = []
    for w in workouts:
        sets = sets_by_workout.get(w.id, [])
        pr_names = []
        for s in sets:
            if s.is_pr and s.exercise not in pr_names:
                pr_names.append(s.exercise)
        out.append(
            schemas.WorkoutOut(
                id=w.id,
                user_id=w.user_id,
                body_part=w.body_part,
                muscles=w.muscles or [],
                is_cardio=bool(w.is_cardio),
                duration_minutes=w.duration_minutes,
                calories=w.calories,
                media=w.media or [],
                notes=w.notes,
                logged_on=w.logged_on,
                created_at=w.created_at,
                sets=[schemas.SetOut.model_validate(s) for s in sets],
                pr_exercises=pr_names,
                reaction_counts=counts.get(w.id, {}),
                my_reactions=mine.get(w.id, []),
                comment_count=comment_counts.get(w.id, 0),
            )
        )
    return out
