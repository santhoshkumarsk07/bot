"""Order Management System.

The single path every order takes:

    OMS.place_order()
      -> idempotency check (client_order_id)
      -> persist Order(PENDING)
      -> risk pre-check (blocks -> Order REJECTED + audit)
      -> route to the account's broker
      -> update Order status from the broker result
      -> on FILL, create/raise a Trade for the dashboard
      -> audit every step

Strategy code and routers never talk to a broker directly — only through here.
"""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from .. import brokers
from ..brokers.base import OrderRequest
from ..models import BrokerAccount, Order, Trade, User, utcnow
from . import audit, risk


class OMSError(Exception):
    pass


def _active_account(db: Session, user: User) -> BrokerAccount | None:
    return (
        db.query(BrokerAccount)
        .filter(BrokerAccount.owner_id == user.id, BrokerAccount.is_active == True)  # noqa: E712
        .order_by(BrokerAccount.id.desc())
        .first()
    )


def place_order(
    db: Session,
    user: User,
    *,
    symbol: str,
    side: str,
    quantity: int,
    order_type: str = "MARKET",
    product: str = "MIS",
    limit_price: float | None = None,
    strategy_id: int | None = None,
    client_order_id: str | None = None,
    risk_settings: risk.RiskSettings | None = None,
) -> Order:
    side = side.upper()
    client_order_id = client_order_id or uuid.uuid4().hex

    # Idempotency: a retried submit with the same id returns the existing order.
    existing = (
        db.query(Order).filter(Order.client_order_id == client_order_id).first()
    )
    if existing is not None:
        return existing

    account = _active_account(db, user)
    broker = brokers.build_broker(account)

    order = Order(
        owner_id=user.id,
        broker_account_id=account.id if account else None,
        strategy_id=strategy_id,
        provider=broker.provider,
        client_order_id=client_order_id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        order_type=order_type.upper(),
        product=product,
        limit_price=limit_price,
        status="PENDING",
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    # --- risk pre-check ---
    try:
        price_for_risk = (
            limit_price if limit_price is not None else broker.quote(symbol)["price"]
        )
        risk.check_order(
            db,
            owner_id=user.id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price_for_risk,
            settings=risk_settings or risk.DEFAULT_RISK,
        )
    except risk.RiskRejection as rej:
        order.status = "REJECTED"
        order.status_message = f"risk:{rej.rule}: {rej.message}"
        order.updated_at = utcnow()
        db.commit()
        audit.record(
            db, owner_id=user.id, category="risk", action="order_blocked",
            detail={"order_id": order.id, "rule": rej.rule, "message": rej.message},
        )
        db.refresh(order)
        return order

    # --- route to broker ---
    try:
        result = broker.place_order(
            OrderRequest(
                symbol=symbol, side=side, quantity=quantity,
                order_type=order_type.upper(), product=product,
                limit_price=limit_price, client_order_id=client_order_id,
                strategy_id=strategy_id,
            )
        )
    except brokers.BrokerError as e:
        order.status = "REJECTED"
        order.status_message = str(e)
        order.updated_at = utcnow()
        db.commit()
        audit.record(
            db, owner_id=user.id, category="order", action="order_rejected",
            detail={"order_id": order.id, "error": str(e)},
        )
        db.refresh(order)
        return order

    order.broker_order_id = result.broker_order_id
    order.status = result.status
    order.filled_quantity = result.filled_quantity
    order.average_price = result.average_price
    order.status_message = result.message
    order.updated_at = utcnow()
    db.commit()

    audit.record(
        db, owner_id=user.id, category="order", action="order_placed",
        detail={
            "order_id": order.id, "provider": broker.provider, "symbol": symbol,
            "side": side, "qty": quantity, "status": order.status,
            "broker_order_id": order.broker_order_id,
        },
    )

    if order.status == "FILLED":
        _apply_fill_to_trades(db, user, order, strategy_id)

    db.refresh(order)
    return order


def _apply_fill_to_trades(db: Session, user: User, order: Order, strategy_id):
    """Translate a filled order into open/closed Trades (long/flat model).

    BUY opens a position; SELL closes the oldest matching open position(s).
    """
    price = order.average_price or 0.0
    if order.side == "BUY":
        trade = Trade(
            owner_id=user.id, strategy_id=strategy_id, symbol=order.symbol,
            side="BUY", quantity=order.filled_quantity, entry_price=price,
            status="OPEN", pnl=0.0, opened_at=utcnow(),
        )
        db.add(trade)
        db.commit()
        db.refresh(trade)
        order.trade_id = trade.id
        db.commit()
    else:  # SELL -> close matching open BUY positions FIFO
        remaining = order.filled_quantity
        open_trades = (
            db.query(Trade)
            .filter(
                Trade.owner_id == user.id, Trade.symbol == order.symbol,
                Trade.status == "OPEN", Trade.side == "BUY",
            )
            .order_by(Trade.opened_at.asc())
            .all()
        )
        for t in open_trades:
            if remaining <= 0:
                break
            if t.quantity <= remaining:
                t.exit_price = price
                t.pnl = round(t.quantity * (price - t.entry_price), 2)
                t.status = "CLOSED"
                t.closed_at = utcnow()
                remaining -= t.quantity
            else:
                # Partial close: close `remaining`, keep the rest open.
                closed = Trade(
                    owner_id=user.id, strategy_id=t.strategy_id, symbol=t.symbol,
                    side="BUY", quantity=remaining, entry_price=t.entry_price,
                    exit_price=price,
                    pnl=round(remaining * (price - t.entry_price), 2),
                    status="CLOSED", opened_at=t.opened_at, closed_at=utcnow(),
                )
                t.quantity -= remaining
                remaining = 0
                db.add(closed)
        db.commit()


def cancel_order(db: Session, user: User, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None or order.owner_id != user.id:
        raise OMSError("Order not found.")
    if order.status in ("FILLED", "CANCELLED", "REJECTED"):
        raise OMSError(f"Order is {order.status}; cannot cancel.")
    account = db.get(BrokerAccount, order.broker_account_id) if order.broker_account_id else None
    broker = brokers.build_broker(account)
    try:
        result = broker.cancel_order(order.broker_order_id or "")
        order.status = result.status
        order.status_message = result.message
    except brokers.BrokerError as e:
        raise OMSError(str(e))
    order.updated_at = utcnow()
    db.commit()
    audit.record(
        db, owner_id=user.id, category="order", action="order_cancelled",
        detail={"order_id": order.id},
    )
    db.refresh(order)
    return order
