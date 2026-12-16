from datetime import date

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models


def challenge_state(c: models.Challenge, today: date) -> str:
    if today < c.start_date:
        return "upcoming"
    if today > c.end_date:
        return "ended"
    return "active"


def metric_values(db: Session, c: models.Challenge, user_ids: list[str]) -> dict[str, float]:
    """Metric total per user over the challenge's date range."""
    values = {uid: 0 for uid in user_ids}
    if not user_ids:
        return values
    W = models.WorkoutLog
    in_range = (W.user_id.in_(user_ids), W.logged_on >= c.start_date, W.logged_on <= c.end_date)

    if c.metric == "workouts":
        # Rest days don't count as workouts.
        rows = (
            db.query(W.user_id, func.count(W.id))
            .filter(*in_range, W.body_part != "rest day")
            .group_by(W.user_id)
            .all()
        )
    elif c.metric == "minutes":
        rows = db.query(W.user_id, func.coalesce(func.sum(W.duration_minutes), 0)).filter(*in_range).group_by(W.user_id).all()
    elif c.metric == "calories":
        rows = db.query(W.user_id, func.coalesce(func.sum(W.calories), 0)).filter(*in_range).group_by(W.user_id).all()
    else:  # volume = sum(weight * reps) over all sets
        S = models.ExerciseSet
        rows = (
            db.query(S.user_id, func.coalesce(func.sum(S.weight * S.reps), 0))
            .join(W, W.id == S.workout_id)
            .filter(*in_range)
            .group_by(S.user_id)
            .all()
        )
    for uid, v in rows:
        values[uid] = round(float(v), 1) if c.metric == "volume" else int(v)
    return values


def standings(db: Session, c: models.Challenge) -> list[dict]:
    """Joined members ordered best-first, with competition ranks (ties share a rank)."""
    members = db.query(models.ChallengeMember).filter_by(challenge_id=c.id, status="joined").all()
    uids = [m.user_id for m in members]
    values = metric_values(db, c, uids)
    profiles = {p.id: p for p in db.query(models.Profile).filter(models.Profile.id.in_(uids)).all()} if uids else {}
    ordered = sorted(uids, key=lambda u: (-values[u], profiles[u].username))
    out, last_val, last_rank = [], None, 0
    for i, uid in enumerate(ordered, start=1):
        rank = last_rank if values[uid] == last_val else i
        last_val, last_rank = values[uid], rank
        p = profiles[uid]
        out.append(
            {"user_id": uid, "username": p.username, "display_name": p.display_name,
             "avatar_url": p.avatar_url, "value": values[uid], "rank": rank}
        )
    return out


def active_challenge_ids_for(db: Session, user_id: str, on: date) -> list[str]:
    rows = (
        db.query(models.Challenge.id)
        .join(models.ChallengeMember, models.ChallengeMember.challenge_id == models.Challenge.id)
        .filter(
            models.ChallengeMember.user_id == user_id,
            models.ChallengeMember.status == "joined",
            models.Challenge.start_date <= on,
            models.Challenge.end_date >= on,
        )
        .all()
    )
    return [r[0] for r in rows]
