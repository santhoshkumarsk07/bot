from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_role
from ..models import Order, User
from ..schemas import OrderCreate, OrderOut
from ..services import oms, risk

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.get("", response_model=list[OrderOut])
def list_orders(
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(Order)
        .filter(Order.owner_id == current_user.id)
        .order_by(Order.created_at.desc())
        .limit(limit)
        .all()
    )
    return [OrderOut.model_validate(r) for r in rows]


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    if payload.order_type.upper() == "LIMIT" and payload.limit_price is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="limit_price is required for LIMIT orders.",
        )
    order = oms.place_order(
        db, current_user,
        symbol=payload.symbol, side=payload.side, quantity=payload.quantity,
        order_type=payload.order_type, product=payload.product,
        limit_price=payload.limit_price, strategy_id=payload.strategy_id,
        risk_settings=risk.load_settings(db, current_user.id),
    )
    return OrderOut.model_validate(order)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    try:
        order = oms.cancel_order(db, current_user, order_id)
    except oms.OMSError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return OrderOut.model_validate(order)
