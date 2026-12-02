from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Strategy, Trade, User
from ..schemas import DashboardSummary, TradeOut

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    trades = (
        db.query(Trade)
        .filter(Trade.owner_id == current_user.id)
        .order_by(Trade.opened_at.asc())
        .all()
    )
    closed = [t for t in trades if t.status == "CLOSED"]
    open_trades = [t for t in trades if t.status == "OPEN"]

    realized = round(sum(t.pnl for t in closed), 2)
    unrealized = round(sum(t.pnl for t in open_trades), 2)
    wins = sum(1 for t in closed if t.pnl > 0)
    win_rate = round((wins / len(closed)) * 100.0, 2) if closed else 0.0

    # Build a cumulative realized-P&L equity curve from closed trades.
    equity_curve = []
    running = 0.0
    for t in closed:
        running += t.pnl
        equity_curve.append(
            {
                "t": (t.closed_at or t.opened_at).isoformat(),
                "pnl": round(running, 2),
            }
        )

    active_strategies = (
        db.query(Strategy)
        .filter(Strategy.owner_id == current_user.id, Strategy.status == "live")
        .count()
    )

    recent = sorted(trades, key=lambda t: t.opened_at, reverse=True)[:10]

    return DashboardSummary(
        total_pnl=round(realized + unrealized, 2),
        realized_pnl=realized,
        unrealized_pnl=unrealized,
        open_positions=len(open_trades),
        closed_trades=len(closed),
        win_rate=win_rate,
        active_strategies=active_strategies,
        equity_curve=equity_curve,
        recent_trades=[TradeOut.model_validate(t) for t in recent],
    )
