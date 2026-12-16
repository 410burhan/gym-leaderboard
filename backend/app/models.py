import uuid
from datetime import datetime, date

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, Text, Date, DateTime, JSON, ForeignKey, UniqueConstraint
)
from sqlalchemy.orm import relationship

from app.database import Base


def gen_uuid():
    return str(uuid.uuid4())


# Legacy single-label body parts. Old logs use these; new logs use MUSCLES below.
BODY_PARTS = ["push", "pull", "legs", "core", "cardio", "full body", "rest day"]

# Selectable muscle groups on the anatomy map.
MUSCLES = [
    "shoulders", "chest", "traps", "lats", "lower_back", "triceps", "biceps",
    "forearms", "abs", "glutes", "quads", "hamstrings", "calves",
]

# How old single-label logs count toward the muscle heatmap.
LEGACY_MUSCLES = {
    "push": ["chest", "shoulders", "triceps"],
    "pull": ["traps", "lats", "biceps", "forearms"],
    "legs": ["quads", "hamstrings", "glutes", "calves"],
    "core": ["abs", "lower_back"],
    "full body": list(MUSCLES),
}

REACTION_KINDS = ["fire", "strong", "clap"]
CHALLENGE_METRICS = ["workouts", "volume", "minutes", "calories"]


class Profile(Base):
    """
    The canonical identity for a user - one row per auth user, created right
    after signup. This replaces the old per-group display_name: a username
    and display name now belong to the PERSON, not to their membership in
    any particular group, since there are no groups anymore.
    """
    __tablename__ = "profiles"

    # Same value as the Supabase auth user id (the JWT's `sub` claim) - not a
    # separate generated id, so a profile row IS the user, one-to-one.
    id = Column(String(36), primary_key=True)
    username = Column(String(30), unique=True, nullable=False, index=True)
    display_name = Column(String(60), nullable=False)
    bio = Column(String(160), nullable=True)
    avatar_url = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Follow(Base):
    """Directed follow relationship: follower_id follows followed_id."""
    __tablename__ = "follows"
    __table_args__ = (UniqueConstraint("follower_id", "followed_id", name="uq_follow_pair"),)

    id = Column(String(36), primary_key=True, default=gen_uuid)
    follower_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    followed_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class WorkoutLog(Base):
    """A single logged workout. Global to the user now - no group_id."""
    __tablename__ = "workout_logs"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    # Display summary: a legacy BODY_PARTS value, or the chosen muscles joined
    # ("chest, triceps"). The structured list lives in `muscles`.
    body_part = Column(String, nullable=False)
    muscles = Column(JSON, nullable=True)       # list of MUSCLES keys
    is_cardio = Column(Boolean, nullable=False, default=False)
    duration_minutes = Column(Integer, nullable=True)  # cardio only
    calories = Column(Integer, nullable=True)          # cardio only
    media = Column(JSON, nullable=True)         # [{"url": ..., "type": "image"|"video"}]
    notes = Column(Text, nullable=True)
    logged_on = Column(Date, default=date.today)
    created_at = Column(DateTime, default=datetime.utcnow)


class Post(Base):
    """
    A PR video post. video_url points at a file in Supabase Storage - the
    browser uploads the video directly to Storage (never through this
    backend) and hands us back the resulting public URL to store here.
    Optionally linked to a specific workout log the PR happened during.
    """
    __tablename__ = "posts"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    workout_id = Column(String(36), ForeignKey("workout_logs.id"), nullable=True)
    video_url = Column(Text, nullable=False)
    caption = Column(String(280), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class Like(Base):
    """A like on a post. One like per (user, post) pair, enforced below."""
    __tablename__ = "likes"
    __table_args__ = (UniqueConstraint("post_id", "user_id", name="uq_like_pair"),)

    id = Column(String(36), primary_key=True, default=gen_uuid)
    post_id = Column(String(36), ForeignKey("posts.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Comment(Base):
    """A comment on a post."""
    __tablename__ = "comments"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    post_id = Column(String(36), ForeignKey("posts.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    body = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class ExerciseSet(Base):
    """One set of one exercise inside a workout (bench press, 185 lb x 8)."""
    __tablename__ = "exercise_sets"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    workout_id = Column(String(36), ForeignKey("workout_logs.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    exercise = Column(String(60), nullable=False)       # as typed, e.g. "Bench Press"
    exercise_key = Column(String(60), nullable=False, index=True)  # lowercased/trimmed, used for PR matching
    set_number = Column(Integer, nullable=False, default=1)
    reps = Column(Integer, nullable=False)
    weight = Column(Float, nullable=False, default=0)   # lb; 0 means bodyweight
    is_pr = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class WorkoutTemplate(Base):
    """A saved workout the user can start from again ("Push day")."""
    __tablename__ = "workout_templates"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    name = Column(String(60), nullable=False)
    payload = Column(JSON, nullable=False)  # {muscles, is_cardio, sets: [{exercise, reps, weight}]}
    created_at = Column(DateTime, default=datetime.utcnow)


class WorkoutReaction(Base):
    __tablename__ = "workout_reactions"
    __table_args__ = (UniqueConstraint("workout_id", "user_id", "kind", name="uq_workout_reaction"),)

    id = Column(String(36), primary_key=True, default=gen_uuid)
    workout_id = Column(String(36), ForeignKey("workout_logs.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    kind = Column(String(10), nullable=False)  # one of REACTION_KINDS
    created_at = Column(DateTime, default=datetime.utcnow)


class WorkoutComment(Base):
    __tablename__ = "workout_comments"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    workout_id = Column(String(36), ForeignKey("workout_logs.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    body = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Challenge(Base):
    """A time-boxed competition between friends ("most workouts this week")."""
    __tablename__ = "challenges"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    creator_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    title = Column(String(80), nullable=False)
    metric = Column(String(12), nullable=False)  # one of CHALLENGE_METRICS
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)      # inclusive
    created_at = Column(DateTime, default=datetime.utcnow)


class ChallengeMember(Base):
    __tablename__ = "challenge_members"
    __table_args__ = (UniqueConstraint("challenge_id", "user_id", name="uq_challenge_member"),)

    id = Column(String(36), primary_key=True, default=gen_uuid)
    challenge_id = Column(String(36), ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    status = Column(String(10), nullable=False, default="invited")  # invited | joined
    created_at = Column(DateTime, default=datetime.utcnow)


class CheckIn(Base):
    """'Working out now' - active until ended or until CHECKIN_HOURS pass."""
    __tablename__ = "checkins"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    gym_name = Column(String(80), nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow, index=True)
    ended_at = Column(DateTime, nullable=True)


class BuddyInvite(Base):
    """'I'm hitting legs at 6, who's in?'"""
    __tablename__ = "buddy_invites"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    message = Column(String(140), nullable=False)
    gym_name = Column(String(80), nullable=True)
    starts_at = Column(DateTime, nullable=False, index=True)  # naive UTC
    created_at = Column(DateTime, default=datetime.utcnow)


class BuddyRsvp(Base):
    __tablename__ = "buddy_rsvps"
    __table_args__ = (UniqueConstraint("invite_id", "user_id", name="uq_buddy_rsvp"),)

    id = Column(String(36), primary_key=True, default=gen_uuid)
    invite_id = Column(String(36), ForeignKey("buddy_invites.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class PushSubscription(Base):
    """A browser/device endpoint that can receive web push for a user."""
    __tablename__ = "push_subscriptions"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    user_id = Column(String(36), ForeignKey("profiles.id"), nullable=False, index=True)
    endpoint = Column(Text, nullable=False, unique=True)
    p256dh = Column(Text, nullable=False)
    auth = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
