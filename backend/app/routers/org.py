from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_role
from ..models import ROLES, Organization, User, utcnow
from ..schemas import (
    MemberCreate,
    MemberOut,
    OrgOut,
    OrgRename,
    RoleUpdate,
    UserOut,
)
from ..security import hash_password
from ..services import audit

router = APIRouter(prefix="/api/org", tags=["organization"])


@router.get("")
def get_org(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    org = db.get(Organization, current_user.org_id) if current_user.org_id else None
    members = (
        db.query(User).filter(User.org_id == current_user.org_id).order_by(User.id).all()
        if current_user.org_id
        else [current_user]
    )
    return {
        "organization": OrgOut.model_validate(org).model_dump() if org else None,
        "me": UserOut.model_validate(current_user).model_dump(),
        "members": [MemberOut.model_validate(m).model_dump() for m in members],
        "roles": list(ROLES),
    }


@router.put("", response_model=OrgOut)
def rename_org(
    payload: OrgRename,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    org = db.get(Organization, current_user.org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    org.name = payload.name
    db.commit()
    db.refresh(org)
    return OrgOut.model_validate(org)


@router.post("/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(
    payload: MemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    if payload.role not in ROLES:
        raise HTTPException(status_code=422, detail=f"role must be one of {list(ROLES)}.")
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="A user with that email already exists.")
    member = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        org_id=current_user.org_id,
        role=payload.role,
    )
    db.add(member)
    db.commit()
    db.refresh(member)
    audit.record(
        db, owner_id=current_user.id, category="org", action="member_added",
        detail={"member_id": member.id, "email": email, "role": payload.role},
    )
    return MemberOut.model_validate(member)


@router.patch("/members/{member_id}/role", response_model=MemberOut)
def change_role(
    member_id: int,
    payload: RoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    if payload.role not in ROLES:
        raise HTTPException(status_code=422, detail=f"role must be one of {list(ROLES)}.")
    member = db.get(User, member_id)
    if member is None or member.org_id != current_user.org_id:
        raise HTTPException(status_code=404, detail="Member not found in your organization.")
    if member.id == current_user.id and payload.role != "admin":
        # Prevent an admin from locking themselves out if they are the last admin.
        other_admins = (
            db.query(User)
            .filter(
                User.org_id == current_user.org_id,
                User.role == "admin",
                User.id != current_user.id,
            )
            .count()
        )
        if other_admins == 0:
            raise HTTPException(
                status_code=422,
                detail="You are the only admin; promote another admin first.",
            )
    member.role = payload.role
    db.commit()
    db.refresh(member)
    audit.record(
        db, owner_id=current_user.id, category="org", action="role_changed",
        detail={"member_id": member.id, "role": payload.role},
    )
    return MemberOut.model_validate(member)


@router.delete("/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    member_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    member = db.get(User, member_id)
    if member is None or member.org_id != current_user.org_id:
        raise HTTPException(status_code=404, detail="Member not found in your organization.")
    if member.id == current_user.id:
        raise HTTPException(status_code=422, detail="You cannot remove yourself.")
    db.delete(member)
    db.commit()
    audit.record(
        db, owner_id=current_user.id, category="org", action="member_removed",
        detail={"member_id": member_id},
    )
