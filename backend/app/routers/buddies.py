from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, CurrentUser
from app import models, schemas
from app.push import notify
from app.routers.profiles import require_profile

router = APIRouter(prefix="/buddies", tags=["buddies"])


def _person(p: models.Profile) -> schemas.BuddyPerson:
    return schemas.BuddyPerson(username=p.username, display_name=p.display_name, avatar_url=p.avatar_url)


def _build(db: Session, invites: list[models.BuddyInvite], viewer_id: str) -> list[schemas.BuddyOut]:
    if not invites:
        return []
    ids = [i.id for i in invites]
    rsvps = db.query(models.BuddyRsvp).filter(models.BuddyRsvp.invite_id.in_(ids)).order_by(models.BuddyRsvp.created_at).all()
    uids = {i.user_id for i in invites} | {r.user_id for r in rsvps}
    profiles = {p.id: p for p in db.query(models.Profile).filter(models.Profile.id.in_(uids)).all()}
    going: dict[str, list[models.BuddyRsvp]] = {}
    for r in rsvps:
        going.setdefault(r.invite_id, []).append(r)
    return [
        schemas.BuddyOut(
            id=i.id, user=_person(profiles[i.user_id]), message=i.message, gym_name=i.gym_name,
            starts_at=i.starts_at, going=[_person(profiles[r.user_id]) for r in going.get(i.id, [])],
            going_by_me=any(r.user_id == viewer_id for r in going.get(i.id, [])),
            is_mine=i.user_id == viewer_id,
        )
        for i in invites
    ]


@router.post("", response_model=schemas.BuddyOut, status_code=status.HTTP_201_CREATED)
def create_invite(
    payload: schemas.BuddyCreate, background: BackgroundTasks,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    me = require_profile(db, user.user_id)
    starts = payload.starts_at
    if starts.tzinfo is not None:
        starts = starts.astimezone(timezone.utc).replace(tzinfo=None)
    if starts < datetime.utcnow() - timedelta(minutes=5):
        raise HTTPException(status_code=422, detail="Pick a time in the future")
    inv = models.BuddyInvite(
        user_id=user.user_id, message=payload.message.strip(),
        gym_name=(payload.gym_name or "").strip() or None, starts_at=starts,
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    follower_ids = [f for (f,) in db.query(models.Follow.follower_id).filter_by(followed_id=user.user_id)]
    background.add_task(notify, follower_ids, f"{me.display_name} wants a gym buddy", inv.message, "/buddies")
    return _build(db, [inv], user.user_id)[0]


@router.get("", response_model=list[schemas.BuddyOut])
def list_invites(db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    """Upcoming invites from me and the people I follow."""
    followed = db.query(models.Follow.followed_id).filter_by(follower_id=user.user_id)
    rows = (
        db.query(models.BuddyInvite)
        .filter(
            models.BuddyInvite.starts_at >= datetime.utcnow() - timedelta(hours=2),
            (models.BuddyInvite.user_id.in_(followed)) | (models.BuddyInvite.user_id == user.user_id),
        )
        .order_by(models.BuddyInvite.starts_at)
        .limit(50)
        .all()
    )
    return _build(db, rows, user.user_id)


def _invite_or_404(db: Session, invite_id: str) -> models.BuddyInvite:
    inv = db.query(models.BuddyInvite).filter_by(id=invite_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invite not found")
    return inv


@router.post("/{invite_id}/rsvp", status_code=status.HTTP_204_NO_CONTENT)
def rsvp(
    invite_id: str, background: BackgroundTasks,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    me = require_profile(db, user.user_id)
    inv = _invite_or_404(db, invite_id)
    if db.query(models.BuddyRsvp).filter_by(invite_id=invite_id, user_id=user.user_id).first():
        return
    db.add(models.BuddyRsvp(invite_id=invite_id, user_id=user.user_id))
    db.commit()
    if inv.user_id != user.user_id:
        background.add_task(notify, [inv.user_id], "Someone's in", f"{me.display_name} is in for \"{inv.message}\"", "/buddies")


@router.delete("/{invite_id}/rsvp", status_code=status.HTTP_204_NO_CONTENT)
def cancel_rsvp(invite_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    _invite_or_404(db, invite_id)
    r = db.query(models.BuddyRsvp).filter_by(invite_id=invite_id, user_id=user.user_id).first()
    if r:
        db.delete(r)
        db.commit()


@router.delete("/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invite(invite_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    inv = _invite_or_404(db, invite_id)
    if inv.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="You can only delete your own invites")
    db.query(models.BuddyRsvp).filter_by(invite_id=invite_id).delete()
    db.delete(inv)
    db.commit()
