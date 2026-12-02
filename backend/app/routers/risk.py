from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_role
from ..models import RiskProfile, User
from ..schemas import RiskSettingsSchema
from ..services import audit

router = APIRouter(prefix="/api/risk", tags=["risk"])


def _get_or_create(db: Session, owner_id: int) -> RiskProfile:
    profile = db.query(RiskProfile).filter(RiskProfile.owner_id == owner_id).first()
    if profile is None:
        profile = RiskProfile(owner_id=owner_id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("", response_model=RiskSettingsSchema)
def get_settings(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return RiskSettingsSchema.model_validate(
        _get_or_create(db, current_user.id), from_attributes=True
    )


@router.put("", response_model=RiskSettingsSchema)
def update_settings(
    payload: RiskSettingsSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    profile = _get_or_create(db, current_user.id)
    for key, value in payload.model_dump().items():
        setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    audit.record(
        db, owner_id=current_user.id, category="risk", action="settings_updated",
        detail=payload.model_dump(),
    )
    return RiskSettingsSchema.model_validate(profile, from_attributes=True)


@router.post("/kill-switch", response_model=RiskSettingsSchema)
def toggle_kill_switch(
    on: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    profile = _get_or_create(db, current_user.id)
    profile.kill_switch = on
    db.commit()
    db.refresh(profile)
    audit.record(
        db, owner_id=current_user.id, category="risk", action="kill_switch",
        detail={"enabled": on},
    )
    return RiskSettingsSchema.model_validate(profile, from_attributes=True)
