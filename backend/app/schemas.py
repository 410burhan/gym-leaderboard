import re
from datetime import date, datetime
from pydantic import BaseModel, Field, field_validator, model_validator

from app.models import BODY_PARTS, MUSCLES

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,30}$")


# ---- Profiles ----

class ProfileCreate(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    display_name: str = Field(min_length=1, max_length=60)
    bio: str | None = Field(default=None, max_length=160)

    @field_validator("username")
    @classmethod
    def username_format(cls, v: str) -> str:
        v = v.lower()
        if not USERNAME_RE.match(v):
            raise ValueError("Username must be 3-30 characters: lowercase letters, numbers, underscores only")
        return v


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    bio: str | None = Field(default=None, max_length=160)
    avatar_url: str | None = None


class ProfileOut(BaseModel):
    id: str
    username: str
    display_name: str
    bio: str | None
    avatar_url: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class ProfilePublic(ProfileOut):
    """Profile view as seen by someone else - adds social counts and whether
    the viewer already follows this person."""
    follower_count: int
    following_count: int
    workout_count: int
    is_following: bool


# ---- Follows ----

class FollowOut(BaseModel):
    follower_id: str
    followed_id: str
    created_at: datetime

    class Config:
        from_attributes = True


# ---- Workouts ----

class SetIn(BaseModel):
    exercise: str = Field(min_length=1, max_length=60)
    reps: int = Field(ge=1, le=1000)
    weight: float = Field(default=0, ge=0, le=2000)  # lb; 0 = bodyweight


class SetOut(BaseModel):
    id: str
    exercise: str
    set_number: int
    reps: int
    weight: float
    is_pr: bool

    class Config:
        from_attributes = True


class MediaItem(BaseModel):
    url: str = Field(min_length=1, max_length=1000)
    type: str = "image"  # image | video

    @field_validator("type")
    @classmethod
    def type_valid(cls, v: str) -> str:
        if v not in ("image", "video"):
            raise ValueError("media type must be image or video")
        return v


class WorkoutCreate(BaseModel):
    # New style: pick muscles on the map and/or flag cardio.
    muscles: list[str] = Field(default_factory=list, max_length=len(MUSCLES))
    is_cardio: bool = False
    # Legacy single label - still accepted so old clients/logs keep working.
    body_part: str | None = None

    duration_minutes: int | None = Field(default=None, ge=0, le=600)
    calories: int | None = Field(default=None, ge=0, le=10000)
    sets: list[SetIn] = Field(default_factory=list, max_length=100)
    media: list[MediaItem] = Field(default_factory=list, max_length=10)
    notes: str | None = Field(default=None, max_length=500)
    logged_on: date | None = None

    @field_validator("body_part")
    @classmethod
    def body_part_valid(cls, v: str | None) -> str | None:
        if v is not None and v not in BODY_PARTS:
            raise ValueError(f"body_part must be one of {BODY_PARTS}")
        return v

    @field_validator("muscles")
    @classmethod
    def muscles_valid(cls, v: list[str]) -> list[str]:
        bad = [m for m in v if m not in MUSCLES]
        if bad:
            raise ValueError(f"unknown muscle(s) {bad}; must be from {MUSCLES}")
        return list(dict.fromkeys(v))  # de-dupe, keep order

    @model_validator(mode="after")
    def needs_something(self):
        if not (self.muscles or self.is_cardio or self.body_part):
            raise ValueError("Pick at least one muscle group or mark the workout as cardio")
        if self.is_cardio and self.duration_minutes is None and self.calories is None and not self.body_part:
            raise ValueError("Cardio needs minutes, calories, or both")
        return self


class WorkoutOut(BaseModel):
    id: str
    user_id: str
    body_part: str
    muscles: list[str] = []
    is_cardio: bool = False
    duration_minutes: int | None = None
    calories: int | None = None
    media: list[MediaItem] = []
    notes: str | None = None
    logged_on: date
    created_at: datetime
    sets: list[SetOut] = []
    pr_exercises: list[str] = []
    reaction_counts: dict[str, int] = {}
    my_reactions: list[str] = []
    comment_count: int = 0

    class Config:
        from_attributes = True


class WorkoutCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=500)


class WorkoutCommentOut(BaseModel):
    id: str
    workout_id: str
    user_id: str
    username: str
    display_name: str
    avatar_url: str | None
    body: str
    created_at: datetime


# ---- Templates ----

class TemplateSet(BaseModel):
    exercise: str = Field(min_length=1, max_length=60)
    reps: int = Field(ge=1, le=1000)
    weight: float = Field(default=0, ge=0, le=2000)


class TemplatePayload(BaseModel):
    muscles: list[str] = Field(default_factory=list)
    is_cardio: bool = False
    sets: list[TemplateSet] = Field(default_factory=list, max_length=100)

    @field_validator("muscles")
    @classmethod
    def muscles_valid(cls, v: list[str]) -> list[str]:
        bad = [m for m in v if m not in MUSCLES]
        if bad:
            raise ValueError(f"unknown muscle(s) {bad}")
        return v


class TemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    payload: TemplatePayload


class TemplateOut(BaseModel):
    id: str
    name: str
    payload: TemplatePayload
    created_at: datetime

    class Config:
        from_attributes = True


# ---- Feed ----

class FeedEntry(BaseModel):
    workout: WorkoutOut
    username: str
    display_name: str
    avatar_url: str | None


# ---- Posts ----

class PostCreate(BaseModel):
    video_url: str = Field(min_length=1)  # public URL from Supabase Storage, uploaded client-side
    caption: str | None = Field(default=None, max_length=280)
    workout_id: str | None = None


class PostOut(BaseModel):
    id: str
    user_id: str
    username: str
    display_name: str
    avatar_url: str | None
    workout_id: str | None
    video_url: str
    caption: str | None
    created_at: datetime
    like_count: int
    comment_count: int
    liked_by_me: bool


# ---- Comments ----

class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=500)


class CommentOut(BaseModel):
    id: str
    post_id: str
    user_id: str
    username: str
    display_name: str
    avatar_url: str | None
    body: str
    created_at: datetime


# ---- Challenges ----

class ChallengeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    metric: str
    start_date: date
    end_date: date
    invite_usernames: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("metric")
    @classmethod
    def metric_valid(cls, v: str) -> str:
        from app.models import CHALLENGE_METRICS
        if v not in CHALLENGE_METRICS:
            raise ValueError(f"metric must be one of {CHALLENGE_METRICS}")
        return v

    @model_validator(mode="after")
    def dates_ok(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if (self.end_date - self.start_date).days > 92:
            raise ValueError("Challenges can run for at most about 3 months")
        return self


class StandingOut(BaseModel):
    user_id: str
    username: str
    display_name: str
    avatar_url: str | None
    value: float
    rank: int


class ChallengeOut(BaseModel):
    id: str
    title: str
    metric: str
    start_date: date
    end_date: date
    state: str  # upcoming | active | ended
    creator_username: str
    my_status: str | None  # invited | joined | None
    joined_count: int
    leader: StandingOut | None = None  # current leader, or the winner once ended


class ChallengeDetail(ChallengeOut):
    standings: list[StandingOut]
    invited: list[str]  # usernames still pending
    winners: list[StandingOut]  # rank-1 entries once the challenge has ended (ties -> several)


# ---- Check-ins ----

class CheckInCreate(BaseModel):
    gym_name: str | None = Field(default=None, max_length=80)


class CheckInOut(BaseModel):
    id: str
    user_id: str
    username: str
    display_name: str
    avatar_url: str | None
    gym_name: str | None
    started_at: datetime


# ---- Buddy invites ----

class BuddyCreate(BaseModel):
    message: str = Field(min_length=1, max_length=140)
    gym_name: str | None = Field(default=None, max_length=80)
    starts_at: datetime  # ISO 8601; a timezone offset is honored, naive means UTC


class BuddyPerson(BaseModel):
    username: str
    display_name: str
    avatar_url: str | None


class BuddyOut(BaseModel):
    id: str
    user: BuddyPerson
    message: str
    gym_name: str | None
    starts_at: datetime  # UTC
    going: list[BuddyPerson]
    going_by_me: bool
    is_mine: bool


# ---- Push ----

class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscribe(BaseModel):
    endpoint: str = Field(min_length=1)
    keys: PushKeys


class PushUnsubscribe(BaseModel):
    endpoint: str
