import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import brokers
from ..brokers import PROVIDERS
from ..crypto import encrypt
from ..database import get_db
from ..deps import get_current_user, require_role
from ..models import BrokerAccount, User, utcnow
from ..schemas import BrokerAccountCreate, BrokerAccountOut
from ..services import audit

router = APIRouter(prefix="/api/brokers", tags=["brokers"])


@router.get("/providers")
def providers(current_user: User = Depends(get_current_user)):
    """Supported brokers and which config/secret fields each needs."""
    return PROVIDERS


@router.get("/accounts", response_model=list[BrokerAccountOut])
def list_accounts(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    rows = (
        db.query(BrokerAccount)
        .filter(BrokerAccount.owner_id == current_user.id)
        .order_by(BrokerAccount.created_at.desc())
        .all()
    )
    return [BrokerAccountOut.model_validate(r) for r in rows]


@router.post("/accounts", response_model=BrokerAccountOut, status_code=status.HTTP_201_CREATED)
def connect_account(
    payload: BrokerAccountCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    if payload.provider not in PROVIDERS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown provider. Supported: {sorted(PROVIDERS)}.",
        )
    account = BrokerAccount(
        owner_id=current_user.id,
        provider=payload.provider,
        label=payload.label or PROVIDERS[payload.provider]["label"],
        config=payload.config,
        secrets_enc=encrypt(json.dumps(payload.secrets)) if payload.secrets else "",
        live_enabled=payload.live_enabled and PROVIDERS[payload.provider]["supports_live"],
        status="disconnected",
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    audit.record(
        db, owner_id=current_user.id, category="broker", action="account_connected",
        detail={"account_id": account.id, "provider": account.provider},
    )
    return BrokerAccountOut.model_validate(account)


def _owned(db: Session, user: User, account_id: int) -> BrokerAccount:
    acc = db.get(BrokerAccount, account_id)
    if acc is None or acc.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Broker account not found.")
    return acc


@router.post("/accounts/{account_id}/test")
def test_account(
    account_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    account = _owned(db, current_user, account_id)
    broker = brokers.build_broker(account)
    try:
        info = broker.connect()
        account.status = "connected"
        account.last_connected_at = utcnow()
        db.commit()
        return {"ok": True, "info": info}
    except brokers.BrokerError as e:
        account.status = "error"
        db.commit()
        return {"ok": False, "error": str(e)}


@router.post("/accounts/{account_id}/live")
def set_live(
    account_id: int,
    enabled: bool,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    account = _owned(db, current_user, account_id)
    if enabled and not PROVIDERS[account.provider]["supports_live"]:
        raise HTTPException(status_code=422, detail="This provider has no live mode.")
    account.live_enabled = enabled
    db.commit()
    audit.record(
        db, owner_id=current_user.id, category="broker",
        action="live_toggled", detail={"account_id": account.id, "enabled": enabled},
    )
    return BrokerAccountOut.model_validate(account)


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_account(
    account_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    account = _owned(db, current_user, account_id)
    db.delete(account)
    db.commit()
    audit.record(
        db, owner_id=current_user.id, category="broker",
        action="account_disconnected", detail={"account_id": account_id},
    )
