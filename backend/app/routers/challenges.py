from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, CurrentUser
from app import models, schemas
from app.push import notify
from app.routers.profiles import require_profile
from app.services.challenges import challenge_state, standings

router = APIRouter(prefix="/challenges", tags=["challenges"])


def _out(db: Session, c: models.Challenge, my_status: str | None, today: date, cls=schemas.ChallengeOut, **extra):
    creator = db.query(models.Profile).filter_by(id=c.creator_id).first()
    st = standings(db, c)
    state = challenge_state(c, today)
    leader = st[0] if st and (st[0]["value"] > 0 or state == "ended") else None
    return cls(
        id=c.id, title=c.title, metric=c.metric, start_date=c.start_date, end_date=c.end_date,
        state=state, creator_username=creator.username, my_status=my_status, joined_count=len(st),
        leader=leader, **extra,
    ), st, state


def _member(db: Session, challenge_id: str, user_id: str) -> models.ChallengeMember | None:
    return db.query(models.ChallengeMember).filter_by(challenge_id=challenge_id, user_id=user_id).first()


def _get_or_404(db: Session, challenge_id: str) -> models.Challenge:
    c = db.query(models.Challenge).filter_by(id=challenge_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Challenge not found")
    return c


@router.post("", response_model=schemas.ChallengeOut, status_code=status.HTTP_201_CREATED)
def create_challenge(
    payload: schemas.ChallengeCreate, background: BackgroundTasks,
    today: date | None = Query(default=None),
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    me = require_profile(db, user.user_id)
    c = models.Challenge(
        creator_id=user.user_id, title=payload.title.strip(), metric=payload.metric,
        start_date=payload.start_date, end_date=payload.end_date,
    )
    db.add(c)
    db.flush()
    db.add(models.ChallengeMember(challenge_id=c.id, user_id=user.user_id, status="joined"))

    names = {n.lower().strip() for n in payload.invite_usernames if n.strip()}
    invited_ids = []
    if names:
        for p in db.query(models.Profile).filter(models.Profile.username.in_(names)).all():
            if p.id != user.user_id:
                db.add(models.ChallengeMember(challenge_id=c.id, user_id=p.id, status="invited"))
                invited_ids.append(p.id)
    db.commit()
    db.refresh(c)
    if invited_ids:
        background.add_task(
            notify, invited_ids, "Challenge invite",
            f"{me.display_name} invited you to \"{c.title}\"", f"/challenges/{c.id}",
        )
    out, _, _ = _out(db, c, "joined", today or date.today())
    return out


@router.get("", response_model=list[schemas.ChallengeOut])
def my_challenges(
    today: date | None = Query(default=None),
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    today = today or date.today()
    rows = (
        db.query(models.Challenge, models.ChallengeMember.status)
        .join(models.ChallengeMember, models.ChallengeMember.challenge_id == models.Challenge.id)
        .filter(models.ChallengeMember.user_id == user.user_id)
        .order_by(models.Challenge.end_date.desc())
        .limit(50)
        .all()
    )
    return [_out(db, c, st, today)[0] for c, st in rows]


@router.get("/{challenge_id}", response_model=schemas.ChallengeDetail)
def challenge_detail(
    challenge_id: str,
    today: date | None = Query(default=None),
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    c = _get_or_404(db, challenge_id)
    m = _member(db, challenge_id, user.user_id)
    if not m:
        raise HTTPException(status_code=403, detail="You're not part of this challenge")
    pending = (
        db.query(models.Profile.username)
        .join(models.ChallengeMember, models.ChallengeMember.user_id == models.Profile.id)
        .filter(models.ChallengeMember.challenge_id == challenge_id, models.ChallengeMember.status == "invited")
        .all()
    )
    out, st, state = _out(
        db, c, m.status, today or date.today(), cls=schemas.ChallengeDetail,
        standings=[], invited=[u for (u,) in pending], winners=[],
    )
    out.standings = [schemas.StandingOut(**s) for s in st]
    if state == "ended" and st and st[0]["value"] > 0:
        out.winners = [schemas.StandingOut(**s) for s in st if s["rank"] == 1]
    return out


@router.post("/{challenge_id}/join", status_code=status.HTTP_204_NO_CONTENT)
def join_challenge(
    challenge_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    require_profile(db, user.user_id)
    _get_or_404(db, challenge_id)
    m = _member(db, challenge_id, user.user_id)
    if not m:
        raise HTTPException(status_code=403, detail="You need an invite to join this challenge")
    m.status = "joined"
    db.commit()


@router.post("/{challenge_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave_challenge(
    challenge_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    c = _get_or_404(db, challenge_id)
    if c.creator_id == user.user_id:
        raise HTTPException(status_code=400, detail="You created this challenge - delete it instead")
    m = _member(db, challenge_id, user.user_id)
    if m:
        db.delete(m)
        db.commit()


@router.delete("/{challenge_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_challenge(
    challenge_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    c = _get_or_404(db, challenge_id)
    if c.creator_id != user.user_id:
        raise HTTPException(status_code=403, detail="Only the creator can delete a challenge")
    db.query(models.ChallengeMember).filter_by(challenge_id=challenge_id).delete()
    db.delete(c)
    db.commit()
