from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, CurrentUser
from app import models, schemas
from app.routers.profiles import require_profile

router = APIRouter(prefix="/templates", tags=["templates"])

MAX_TEMPLATES = 30


@router.get("", response_model=list[schemas.TemplateOut])
def list_templates(db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    return (
        db.query(models.WorkoutTemplate)
        .filter_by(user_id=user.user_id)
        .order_by(models.WorkoutTemplate.created_at.desc())
        .all()
    )


@router.post("", response_model=schemas.TemplateOut, status_code=status.HTTP_201_CREATED)
def create_template(
    payload: schemas.TemplateCreate,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    require_profile(db, user.user_id)
    if db.query(models.WorkoutTemplate).filter_by(user_id=user.user_id).count() >= MAX_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"You can save up to {MAX_TEMPLATES} templates")
    t = models.WorkoutTemplate(user_id=user.user_id, name=payload.name.strip(), payload=payload.payload.model_dump())
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: str,
    db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user),
):
    t = db.query(models.WorkoutTemplate).filter_by(id=template_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    if t.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="You can only delete your own templates")
    db.delete(t)
    db.commit()
