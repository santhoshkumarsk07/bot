"""Paper / manual trading endpoints — now routed through the OMS.

These place real Order records through the risk engine and the active broker
(paper by default). Kept as a focused surface for quick manual trading and for
running a saved strategy's latest signal.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import brokers
from .. import strategies as strat_lib
from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user, require_role
from .. import market_data
from ..models import BrokerAccount, Strategy, Trade, User
from ..schemas import OrderOut, PaperOrderRequest, TradeOut
from ..services import oms, risk

router = APIRouter(prefix="/api/paper", tags=["paper-trading"])


def _active_account(db: Session, user: User) -> BrokerAccount | None:
    return (
        db.query(BrokerAccount)
        .filter(BrokerAccount.owner_id == user.id, BrokerAccount.is_active == True)  # noqa: E712
        .order_by(BrokerAccount.id.desc())
        .first()
    )


@router.get("/broker")
def broker_status(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    settings = get_settings()
    account = _active_account(db, current_user)
    broker = brokers.build_broker(account)
    is_live = broker.mode == "live" and settings.allow_live_trading and (
        account.live_enabled if account else False
    )
    return {
        "mode": "live" if is_live else "paper",
        "provider": broker.provider,
        "live_enabled": is_live,
        "global_live_allowed": settings.allow_live_trading,
        "note": (
            "Paper trading: orders fill at the latest real price via the OMS and risk "
            "engine; no real money."
            if not is_live
            else "LIVE mode active on a connected broker. Real orders will be placed."
        ),
        "supported_examples": ["Kotak Neo", "Alice Blue", "Upstox", "Fyers"],
    }


@router.get("/positions", response_model=list[TradeOut])
def positions(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    rows = (
        db.query(Trade)
        .filter(Trade.owner_id == current_user.id, Trade.status == "OPEN")
        .order_by(Trade.opened_at.desc())
        .all()
    )
    return [TradeOut.model_validate(r) for r in rows]


@router.post("/order", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: PaperOrderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    order = oms.place_order(
        db, current_user,
        symbol=payload.symbol, side=payload.side, quantity=payload.quantity,
        strategy_id=payload.strategy_id,
        risk_settings=risk.load_settings(db, current_user.id),
    )
    return OrderOut.model_validate(order)


@router.post("/close/{trade_id}", response_model=OrderOut)
def close_position(
    trade_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    trade = db.get(Trade, trade_id)
    if trade is None or trade.owner_id != current_user.id or trade.status != "OPEN":
        raise HTTPException(status_code=404, detail="Open trade not found.")
    order = oms.place_order(
        db, current_user,
        symbol=trade.symbol, side="SELL", quantity=trade.quantity,
        strategy_id=trade.strategy_id,
        risk_settings=risk.load_settings(db, current_user.id),
    )
    return OrderOut.model_validate(order)


@router.post("/run-strategy/{strategy_id}")
def run_strategy_signal(
    strategy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    strategy = db.get(Strategy, strategy_id)
    if strategy is None or strategy.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Strategy not found.")

    import pandas as pd

    data = market_data.get_price_data(strategy.symbol, days=400)
    df = pd.DataFrame(
        {"open": data.open, "high": data.high, "low": data.low,
         "close": data.close, "volume": data.volume},
        index=pd.to_datetime(data.dates),
    )
    params = strat_lib.resolve_params(strategy.strategy_type, strategy.params)
    signals = strat_lib.generate_signals(strategy.strategy_type, df, params)
    want_long = bool(signals[-1] == 1)

    open_trade = (
        db.query(Trade)
        .filter(
            Trade.owner_id == current_user.id,
            Trade.strategy_id == strategy_id,
            Trade.status == "OPEN",
        )
        .first()
    )

    action, order = "none", None
    if want_long and open_trade is None:
        order = oms.place_order(
            db, current_user, symbol=strategy.symbol, side="BUY",
            quantity=strategy.quantity, strategy_id=strategy_id,
            risk_settings=risk.load_settings(db, current_user.id),
        )
        action = "opened_long" if order.status == "FILLED" else f"order_{order.status.lower()}"
    elif not want_long and open_trade is not None:
        order = oms.place_order(
            db, current_user, symbol=strategy.symbol, side="SELL",
            quantity=open_trade.quantity, strategy_id=strategy_id,
            risk_settings=risk.load_settings(db, current_user.id),
        )
        action = "closed_position" if order.status == "FILLED" else f"order_{order.status.lower()}"

    return {
        "strategy_id": strategy_id,
        "symbol": data.symbol,
        "data_source": data.source,
        "signal": "long" if want_long else "flat",
        "action": action,
        "order": OrderOut.model_validate(order).model_dump() if order else None,
    }
