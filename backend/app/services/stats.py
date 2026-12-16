from collections import Counter
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import models

WEEKLY_GOAL = 3  # workouts in a Mon-Sun week for it to count toward the week streak


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def day_streaks(days: set[date], today: date) -> tuple[int, int]:
    """(current, best). Current counts back from today - or from yesterday if
    today hasn't been logged yet, so the streak is still alive until the day ends."""
    if not days:
        return 0, 0
    start = today if today in days else today - timedelta(days=1)
    cur = 0
    d = start
    while d in days:
        cur += 1
        d -= timedelta(days=1)
    best, run, prev = 0, 0, None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    return cur, best


def week_streak(days: list[date], today: date) -> int:
    """Consecutive Mon-Sun weeks with >= WEEKLY_GOAL workout days. The current
    week doesn't break the streak until it has ended."""
    per_week = Counter(week_start(d) for d in set(days))
    wk = week_start(today)
    streak = 0
    if per_week.get(wk, 0) >= WEEKLY_GOAL:
        streak += 1
    wk -= timedelta(days=7)
    while per_week.get(wk, 0) >= WEEKLY_GOAL:
        streak += 1
        wk -= timedelta(days=7)
    return streak


def muscles_for(w: models.WorkoutLog) -> list[str]:
    if w.muscles:
        return list(w.muscles)
    return list(models.LEGACY_MUSCLES.get(w.body_part, []))


def user_stats(db: Session, user_id: str, today: date, weeks: int = 12) -> dict:
    W, S = models.WorkoutLog, models.ExerciseSet
    since = week_start(today) - timedelta(days=7 * (weeks - 1))
    all_workouts = db.query(W).filter(W.user_id == user_id, W.body_part != "rest day").all()
    days = {w.logged_on for w in all_workouts}
    cur, best = day_streaks(days, today)

    # Weekly series for the progress charts.
    buckets = [since + timedelta(days=7 * i) for i in range(weeks)]
    series = {b: {"week": b.isoformat(), "workouts": 0, "volume": 0.0, "calories": 0, "minutes": 0} for b in buckets}
    ids_by_week: dict[date, list[str]] = {b: [] for b in buckets}
    for w in all_workouts:
        b = week_start(w.logged_on)
        if b in series:
            series[b]["workouts"] += 1
            series[b]["calories"] += w.calories or 0
            series[b]["minutes"] += w.duration_minutes or 0
            ids_by_week[b].append(w.id)
    wk_of = {wid: b for b, ids in ids_by_week.items() for wid in ids}
    if wk_of:
        for wid, weight, reps in db.query(S.workout_id, S.weight, S.reps).filter(S.workout_id.in_(list(wk_of))).all():
            series[wk_of[wid]]["volume"] += weight * reps
    for row in series.values():
        row["volume"] = round(row["volume"])

    # Heatmap: how many workouts hit each muscle in the last 7 and 30 days.
    heat7, heat30 = Counter(), Counter()
    for w in all_workouts:
        age = (today - w.logged_on).days
        if 0 <= age < 30:
            for m in muscles_for(w):
                heat30[m] += 1
                if age < 7:
                    heat7[m] += 1

    prs = (
        db.query(S, W.logged_on)
        .join(W, W.id == S.workout_id)
        .filter(S.user_id == user_id, S.is_pr.is_(True))
        .order_by(W.logged_on.desc(), S.created_at.desc())
        .limit(10)
        .all()
    )

    this_week = week_start(today)
    return {
        "day_streak": cur,
        "best_day_streak": best,
        "week_streak": week_streak(list(days), today),
        "weekly_goal": WEEKLY_GOAL,
        "workouts_this_week": sum(1 for d in days if week_start(d) == this_week),
        "worked_out_today": today in days,
        "heat_7d": dict(heat7),
        "heat_30d": dict(heat30),
        "weekly": [series[b] for b in buckets],
        "recent_prs": [
            {"exercise": s.exercise, "weight": s.weight, "reps": s.reps, "date": d.isoformat()} for s, d in prs
        ],
    }
