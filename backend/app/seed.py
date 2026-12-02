"""Seed a demo account with sample strategies and trades.

Run once after install:  python -m app.seed
"""
from datetime import timedelta

from .database import Base, SessionLocal, engine
from .models import Organization, Strategy, Trade, User, utcnow
from .security import hash_password

DEMO_EMAIL = "demo@algodesk.app"
DEMO_PASSWORD = "demo1234"


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == DEMO_EMAIL).first():
            print(f"Demo user {DEMO_EMAIL} already exists; skipping.")
            return

        org = Organization(name="Demo Trading Desk")
        db.add(org)
        db.flush()
        user = User(
            name="Demo Trader",
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASSWORD),
            org_id=org.id,
            role="admin",
        )
        db.add(user)
        db.flush()

        s1 = Strategy(
            owner_id=user.id,
            name="Nifty EMA Crossover",
            symbol="NIFTY",
            strategy_type="ema_crossover",
            params={"fast_period": 12, "slow_period": 26},
            quantity=50,
            capital=200000,
            stop_loss_pct=1.5,
            take_profit_pct=3.0,
            status="live",
            notes="Core trend-following strategy on the index.",
        )
        s2 = Strategy(
            owner_id=user.id,
            name="BankNifty RSI Reversion",
            symbol="BANKNIFTY",
            strategy_type="rsi_reversion",
            params={"rsi_period": 14, "oversold": 30, "exit_level": 55},
            quantity=25,
            capital=300000,
            stop_loss_pct=2.0,
            take_profit_pct=5.0,
            status="paper",
            notes="Mean-reversion variant, paper only.",
        )
        db.add_all([s1, s2])
        db.flush()

        now = utcnow()
        sample = [
            ("NIFTY", "BUY", 50, 22010.0, 22180.0, "CLOSED", 10),
            ("NIFTY", "BUY", 50, 22240.0, 22150.0, "CLOSED", 8),
            ("BANKNIFTY", "BUY", 25, 47500.0, 48100.0, "CLOSED", 6),
            ("NIFTY", "BUY", 50, 22300.0, 22470.0, "CLOSED", 3),
            ("BANKNIFTY", "BUY", 25, 48200.0, None, "OPEN", 1),
        ]
        for sym, side, qty, entry, exit_price, st, days_ago in sample:
            pnl = round(qty * ((exit_price - entry) if exit_price else 0.0), 2)
            db.add(
                Trade(
                    owner_id=user.id,
                    strategy_id=s1.id if sym == "NIFTY" else s2.id,
                    symbol=sym,
                    side=side,
                    quantity=qty,
                    entry_price=entry,
                    exit_price=exit_price,
                    pnl=pnl,
                    status=st,
                    opened_at=now - timedelta(days=days_ago),
                    closed_at=(now - timedelta(days=days_ago - 1)) if st == "CLOSED" else None,
                )
            )

        db.commit()

        # --- Options variants + real engine backtests (synthetic data) ---
        from datetime import date as _date, timedelta as _td

        from .models import OptionVariant
        from .options.calendar import default_calendar
        from .options.service import run_variant

        variant_defs = [
            ("Nifty Breakout 150", "NIFTY", {"target_premium": 150, "target_pct": 45, "stop_pct": 25}, 1),
            ("Nifty Breakout 250", "NIFTY", {"target_premium": 250, "target_pct": 35, "stop_pct": 20}, 1),
            ("Sensex Breakout 200", "SENSEX", {"target_premium": 200, "target_pct": 40, "stop_pct": 25}, 1),
        ]
        today = default_calendar.now_ist().date()
        start = today - _td(days=35)
        for name, index, params, lots in variant_defs:
            v = OptionVariant(
                owner_id=user.id, name=name, strategy_key="breakout_momentum",
                index=index, family="ultimate_options", params=params, lots=lots,
                mode="paper", status="running",
            )
            db.add(v)
            db.flush()
            run_variant(db, user, v, start, today, persist=True)

        print("Seeded demo account:")
        print(f"  email:    {DEMO_EMAIL}")
        print(f"  password: {DEMO_PASSWORD}")
        print("  + 3 options variants with backtested trades")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
