"""Fill the database with believable demo data so the app looks lived-in.

Run from the backend/ folder with your venv active and backend/.env pointing at
the database you want to fill (production = your Supabase pooler URL):

    python -m scripts.seed_demo --username burhan            # fill
    python -m scripts.seed_demo --username burhan --live-only # refresh "working out now" + buddy invite
    python -m scripts.seed_demo --username burhan --reset     # remove everything this script made

What it creates
  * 4 demo friends (usernames start with "demo_"; they can't log in) that you
    follow and who follow you, each with ~4 weeks of workouts, lifts and PRs.
  * For YOUR account: 7 workouts on the 7 days before today (a 7-day streak
    that you extend live), with lifts, a cardio day, reactions and comments.
  * A running "Gym Week" challenge you're in, and a pending challenge invite.
  * One friend "working out now" and one open buddy invite.

Your own demo workouts are remembered in backend/.demo_seed_ids.json so --reset
removes exactly those and never touches anything else you logged.
Check-ins expire after 3 hours and buddy invites start 3 hours out, so run
--live-only shortly before you present.
"""
import argparse
import json
import random
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app import models
from app.services.prs import build_sets
from app import schemas

IDS_FILE = Path(__file__).resolve().parent.parent / ".demo_seed_ids.json"
PREFIX = "demo_"

FRIENDS = [
    # username, display name, base strength multiplier, how often they show up
    ("demo_alex", "Alex Rivera", 1.10, 0.85),
    ("demo_maya", "Maya Chen", 0.70, 0.90),
    ("demo_jordan", "Jordan Brooks", 1.00, 0.70),
    ("demo_sam", "Sam Patel", 0.90, 0.60),
]

# split name -> (muscles, [(exercise, base lb, reps)])
SPLITS = {
    "push": (["chest", "shoulders", "triceps"], [("Bench Press", 135, 6), ("Overhead Press", 85, 8), ("Tricep Pushdown", 50, 12)]),
    "pull": (["lats", "traps", "biceps"], [("Barbell Row", 115, 8), ("Lat Pulldown", 100, 10), ("Bicep Curl", 30, 12)]),
    "legs": (["quads", "hamstrings", "glutes", "calves"], [("Back Squat", 185, 5), ("Romanian Deadlift", 155, 8), ("Leg Press", 270, 10)]),
}
ROTATION = ["push", "pull", "legs"]

COMMENTS = ["Beast mode", "Let's go!", "That's a big PR", "Gym tomorrow?", "Strong set", "Locked in", "Insane consistency"]
REACTION_KINDS = ["fire", "strong", "clap"]


def uid_for(username: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"settogether-{username}"))


def local_today() -> date:
    from app.config import settings
    return datetime.now(ZoneInfo(settings.app_timezone)).date()


def _sets_payload(split: str, mult: float, progress: int, rng: random.Random):
    """Three sets per lift; weight creeps up every week so later workouts set PRs."""
    out = []
    for name, base, reps in SPLITS[split][1]:
        w = round((base * mult + 5 * progress) / 5) * 5
        for i in range(3):
            out.append(schemas.SetIn(exercise=name, reps=reps - (1 if i == 2 else 0) + rng.choice([0, 0, 1]), weight=max(w, 5)))
    return out


def _log(db: Session, user_id: str, day: date, split: str | None, mult: float, progress: int,
         rng: random.Random, cardio: tuple[int, int] | None = None) -> models.WorkoutLog:
    """Insert one workout the same way the API does (so PR flags are real)."""
    muscles = list(SPLITS[split][0]) if split else ["abs"]
    sets = _sets_payload(split, mult, progress, rng) if split else []
    label = ", ".join(m.replace("_", " ") for m in muscles)
    if cardio:
        label = f"{label} + cardio"
    w = models.WorkoutLog(
        user_id=user_id, body_part=label, muscles=muscles, is_cardio=bool(cardio),
        duration_minutes=cardio[0] if cardio else None, calories=cardio[1] if cardio else None,
        media=[], logged_on=day,
        created_at=datetime.combine(day, datetime.min.time()) + timedelta(hours=18, minutes=rng.randint(0, 90)),
    )
    db.add(w)
    db.flush()
    db.add_all(build_sets(db, user_id, w.id, sets))
    db.flush()
    return w


def _get_or_create_profile(db: Session, username: str, display: str) -> models.Profile:
    p = db.query(models.Profile).filter_by(username=username).first()
    if not p:
        p = models.Profile(id=uid_for(username), username=username, display_name=display, bio="Demo account")
        db.add(p)
        db.flush()
    return p


def _follow(db: Session, a: str, b: str):
    if not db.query(models.Follow).filter_by(follower_id=a, followed_id=b).first():
        db.add(models.Follow(follower_id=a, followed_id=b))


def refresh_live(db: Session, friends: dict[str, models.Profile], me: models.Profile) -> None:
    """The time-sensitive bits: who's at the gym right now and the upcoming buddy invite."""
    ids = [p.id for p in friends.values()]
    db.query(models.CheckIn).filter(models.CheckIn.user_id.in_(ids)).delete(synchronize_session=False)
    old = [i.id for i in db.query(models.BuddyInvite).filter(models.BuddyInvite.user_id.in_(ids))]
    if old:
        db.query(models.BuddyRsvp).filter(models.BuddyRsvp.invite_id.in_(old)).delete(synchronize_session=False)
        db.query(models.BuddyInvite).filter(models.BuddyInvite.id.in_(old)).delete(synchronize_session=False)
    now = datetime.utcnow()
    db.add(models.CheckIn(user_id=friends["demo_maya"].id, gym_name="Life Time", started_at=now - timedelta(minutes=12)))
    inv = models.BuddyInvite(user_id=friends["demo_alex"].id, message="Hitting legs, who's in?", gym_name="Life Time",
                             starts_at=now + timedelta(hours=3))
    db.add(inv)
    db.flush()
    db.add(models.BuddyRsvp(invite_id=inv.id, user_id=friends["demo_jordan"].id))


def seed(db: Session, username: str, today: date | None = None, seed_value: int = 7) -> dict:
    today = today or local_today()
    me = db.query(models.Profile).filter_by(username=username.lower()).first()
    if not me:
        raise SystemExit(f"No profile with username '{username}'. Sign in to the app and create it first.")
    if db.query(models.Profile).filter(models.Profile.username.like(PREFIX + "%")).count():
        raise SystemExit("Demo data already exists. Run with --reset first, or --live-only to just refresh it.")

    rng = random.Random(seed_value)
    friends = {u: _get_or_create_profile(db, u, d) for u, d, _, _ in FRIENDS}
    for p in friends.values():
        _follow(db, me.id, p.id)
        _follow(db, p.id, me.id)

    # Friends: ~4 weeks of an push/pull/legs rotation, oldest first so PRs are detected correctly.
    friend_workouts: list[models.WorkoutLog] = []
    for username_, _, mult, attendance in FRIENDS:
        p = friends[username_]
        i = rng.randint(0, 2)
        for ago in range(27, -1, -1):
            if ago == 0 and username_ not in ("demo_alex", "demo_maya"):
                continue  # not everyone has trained today
            if rng.random() > attendance:
                continue
            split = ROTATION[i % 3]
            i += 1
            cardio = (rng.choice([20, 25, 30]), rng.choice([180, 220, 280])) if rng.random() < 0.2 else None
            friend_workouts.append(_log(db, p.id, today - timedelta(days=ago), split, mult, (27 - ago) // 7, rng, cardio))

    # You: the 7 days before today -> a 7-day streak, with a cardio day and one core day.
    mine: list[models.WorkoutLog] = []
    plan = [("push", None), ("pull", None), ("legs", None), (None, (30, 300)), ("push", None), ("pull", None), ("legs", (20, 200))]
    for k, (split, cardio) in enumerate(plan):
        ago = 7 - k
        w = _log(db, me.id, today - timedelta(days=ago), split, 0.85, k // 3, rng, cardio)
        mine.append(w)

    # Reactions + comments, both directions.
    friend_list = list(friends.values())
    for w in mine:
        for f in rng.sample(friend_list, rng.randint(2, 4)):
            db.add(models.WorkoutReaction(workout_id=w.id, user_id=f.id, kind=rng.choice(REACTION_KINDS)))
    for w in rng.sample(mine, 3):
        f = rng.choice(friend_list)
        db.add(models.WorkoutComment(workout_id=w.id, user_id=f.id, body=rng.choice(COMMENTS)))
    for w in friend_workouts[-12:]:
        if w.user_id != me.id:
            db.add(models.WorkoutReaction(workout_id=w.id, user_id=me.id, kind=rng.choice(REACTION_KINDS)))

    # Challenges: one running that you're in, one pending invite.
    monday = today - timedelta(days=today.weekday())
    gym_week = models.Challenge(creator_id=friends["demo_alex"].id, title="Gym Week", metric="workouts",
                                start_date=monday - timedelta(days=7), end_date=monday + timedelta(days=6))
    db.add(gym_week)
    db.flush()
    for p in friend_list + [me]:
        db.add(models.ChallengeMember(challenge_id=gym_week.id, user_id=p.id, status="joined"))
    volume = models.Challenge(creator_id=friends["demo_jordan"].id, title="Volume King", metric="volume",
                              start_date=monday, end_date=monday + timedelta(days=13))
    db.add(volume)
    db.flush()
    for p in friend_list:
        db.add(models.ChallengeMember(challenge_id=volume.id, user_id=p.id, status="joined"))
    db.add(models.ChallengeMember(challenge_id=volume.id, user_id=me.id, status="invited"))

    refresh_live(db, friends, me)
    db.commit()

    IDS_FILE.write_text(json.dumps({"username": me.username, "workout_ids": [w.id for w in mine]}))
    top = (
        db.query(models.ExerciseSet.weight, models.ExerciseSet.reps)
        .filter_by(user_id=me.id, exercise_key="bench press").all()
    )
    best = max(top, key=lambda t: t[0]) if top else None
    return {"friend_workouts": len(friend_workouts), "my_workouts": len(mine), "bench_best": best}


def reset(db: Session) -> int:
    """Remove every row the seed created. Returns how many workouts were deleted."""
    demo_ids = [p.id for p in db.query(models.Profile).filter(models.Profile.username.like(PREFIX + "%"))]
    mine_ids: list[str] = []
    if IDS_FILE.exists():
        mine_ids = json.loads(IDS_FILE.read_text()).get("workout_ids", [])

    W = models.WorkoutLog
    wids = [w.id for w in db.query(W.id).filter(W.user_id.in_(demo_ids))] + mine_ids if demo_ids or mine_ids else []
    if wids:
        for m in (models.ExerciseSet, models.WorkoutReaction, models.WorkoutComment):
            db.query(m).filter(m.workout_id.in_(wids)).delete(synchronize_session=False)
        db.query(models.Post).filter(models.Post.workout_id.in_(wids)).update({"workout_id": None}, synchronize_session=False)
        db.query(W).filter(W.id.in_(wids)).delete(synchronize_session=False)
    if demo_ids:
        # anything the demo accounts did on someone else's workouts
        for m in (models.WorkoutReaction, models.WorkoutComment):
            db.query(m).filter(m.user_id.in_(demo_ids)).delete(synchronize_session=False)
        chs = [c.id for c in db.query(models.Challenge.id).filter(models.Challenge.creator_id.in_(demo_ids))]
        if chs:
            db.query(models.ChallengeMember).filter(models.ChallengeMember.challenge_id.in_(chs)).delete(synchronize_session=False)
            db.query(models.Challenge).filter(models.Challenge.id.in_(chs)).delete(synchronize_session=False)
        db.query(models.ChallengeMember).filter(models.ChallengeMember.user_id.in_(demo_ids)).delete(synchronize_session=False)
        invs = [i.id for i in db.query(models.BuddyInvite.id).filter(models.BuddyInvite.user_id.in_(demo_ids))]
        db.query(models.BuddyRsvp).filter((models.BuddyRsvp.invite_id.in_(invs)) | (models.BuddyRsvp.user_id.in_(demo_ids))).delete(synchronize_session=False)
        db.query(models.BuddyInvite).filter(models.BuddyInvite.user_id.in_(demo_ids)).delete(synchronize_session=False)
        db.query(models.CheckIn).filter(models.CheckIn.user_id.in_(demo_ids)).delete(synchronize_session=False)
        db.query(models.Follow).filter(models.Follow.follower_id.in_(demo_ids) | models.Follow.followed_id.in_(demo_ids)).delete(synchronize_session=False)
        db.query(models.PushSubscription).filter(models.PushSubscription.user_id.in_(demo_ids)).delete(synchronize_session=False)
        db.query(models.Profile).filter(models.Profile.id.in_(demo_ids)).delete(synchronize_session=False)
    db.commit()
    IDS_FILE.unlink(missing_ok=True)
    return len(wids)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--username", required=False, help="your app username (needed to fill or --live-only)")
    ap.add_argument("--reset", action="store_true", help="delete all demo data this script created")
    ap.add_argument("--live-only", action="store_true", help="refresh check-in + buddy invite only")
    args = ap.parse_args()

    from app import migrate
    from app.database import SessionLocal
    migrate.run()
    db = SessionLocal()
    try:
        if args.reset:
            print(f"Removed demo data ({reset(db)} workouts deleted).")
            return
        if not args.username:
            ap.error("--username is required")
        if args.live_only:
            me = db.query(models.Profile).filter_by(username=args.username.lower()).first()
            friends = {p.username: p for p in db.query(models.Profile).filter(models.Profile.username.like(PREFIX + "%"))}
            if not me or "demo_alex" not in friends:
                sys.exit("Run the full seed first.")
            refresh_live(db, friends, me)
            db.commit()
            print("Refreshed: Maya is working out now, Alex has a buddy invite for 3 hours from now.")
            return
        r = seed(db, args.username)
        print(f"Seeded {r['friend_workouts']} friend workouts and {r['my_workouts']} of yours.")
        if r["bench_best"]:
            w, reps = r["bench_best"]
            print(f"\nLive demo tip: your best Bench Press is {w:g} lb. Log {w + 5:g} lb x {reps} on stage and it flags a PR.")
        print("Run with --live-only right before you present, and --reset to clean up.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
