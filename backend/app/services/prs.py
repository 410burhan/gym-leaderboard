"""Personal-record detection.

A set's score is its estimated one-rep max (Epley: weight * (1 + reps/30)),
or just the rep count for bodyweight sets (weight 0). A set is a PR when its
score beats everything the user has logged before for that exercise. The very
first time someone logs an exercise there's nothing to beat, so it is not
flagged (otherwise every new exercise would be a "PR").
"""
from sqlalchemy.orm import Session

from app import models


def normalize_exercise(name: str) -> str:
    return " ".join(name.lower().split())


def score(weight: float, reps: int) -> float:
    return weight * (1 + reps / 30) if weight > 0 else float(reps)


def previous_best(db: Session, user_id: str, exercise_key: str) -> float | None:
    rows = (
        db.query(models.ExerciseSet.weight, models.ExerciseSet.reps)
        .filter_by(user_id=user_id, exercise_key=exercise_key)
        .all()
    )
    if not rows:
        return None
    return max(score(w, r) for w, r in rows)


def build_sets(db: Session, user_id: str, workout_id: str, sets_in) -> list[models.ExerciseSet]:
    """Turns incoming sets into ExerciseSet rows with is_pr / set_number filled in.
    Must be called BEFORE the new rows are added to the session, so
    `previous_best` only sees earlier workouts."""
    best: dict[str, float | None] = {}
    counters: dict[str, int] = {}
    rows = []
    for s in sets_in:
        key = normalize_exercise(s.exercise)
        if key not in best:
            best[key] = previous_best(db, user_id, key)
            counters[key] = 0
        counters[key] += 1
        sc = score(s.weight, s.reps)
        is_pr = best[key] is not None and sc > best[key]
        if best[key] is None or sc > best[key]:
            best[key] = sc
        rows.append(
            models.ExerciseSet(
                workout_id=workout_id,
                user_id=user_id,
                exercise=s.exercise.strip(),
                exercise_key=key,
                set_number=counters[key],
                reps=s.reps,
                weight=s.weight,
                is_pr=is_pr,
            )
        )
    return rows
