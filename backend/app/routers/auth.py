from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import LoginGuard, Organization, User, utcnow
from ..ratelimit import auth_rate_limit
from ..schemas import (
    AccessToken,
    RefreshRequest,
    Token,
    UserCreate,
    UserLogin,
    UserOut,
)
from ..security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from ..services import audit

router = APIRouter(
    prefix="/api/auth", tags=["auth"], dependencies=[Depends(auth_rate_limit)]
)
settings = get_settings()


def _guard(db: Session, email: str) -> LoginGuard:
    guard = db.query(LoginGuard).filter(LoginGuard.email == email).first()
    if guard is None:
        guard = LoginGuard(email=email, failed_count=0)
        db.add(guard)
        db.commit()
        db.refresh(guard)
    return guard


def _tokens(user: User) -> Token:
    return Token(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
        user=UserOut.model_validate(user),
    )


@router.post("/signup", response_model=Token, status_code=status.HTTP_201_CREATED)
def signup(payload: UserCreate, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email already exists.",
        )
    # A new signup creates its own organization and becomes its admin.
    org = Organization(name=f"{payload.name.strip()}'s Organization")
    db.add(org)
    db.flush()
    user = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        org_id=org.id,
        role="admin",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    audit.record(db, owner_id=user.id, category="auth", action="signup", detail={})
    return _tokens(user)


@router.post("/login", response_model=Token)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    email = payload.email.lower()
    guard = _guard(db, email)

    now = utcnow()
    if guard.locked_until is not None and _aware(guard.locked_until) > now:
        remaining = int((_aware(guard.locked_until) - now).total_seconds() // 60) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Account locked after too many failed attempts. Try again in ~{remaining} min.",
        )

    user = db.query(User).filter(User.email == email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        guard.failed_count += 1
        if guard.failed_count >= settings.max_login_attempts:
            guard.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            guard.failed_count = 0
            if user is not None:
                audit.record(
                    db, owner_id=user.id, category="auth", action="account_locked",
                    detail={"minutes": settings.lockout_minutes},
                )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Success: clear the guard.
    guard.failed_count = 0
    guard.locked_until = None
    db.commit()
    audit.record(db, owner_id=user.id, category="auth", action="login", detail={})
    return _tokens(user)


@router.post("/refresh", response_model=AccessToken)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    subject = decode_token(payload.refresh_token, expected_type="refresh")
    if subject is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        )
    try:
        user = db.get(User, int(subject))
    except ValueError:
        user = None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token."
        )
    return AccessToken(access_token=create_access_token(str(user.id)))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


def _aware(dt):
    """SQLite returns naive datetimes; treat stored UTC as UTC-aware."""
    from datetime import timezone

    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
