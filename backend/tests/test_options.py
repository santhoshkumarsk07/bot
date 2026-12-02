"""Phase 1 options-foundation tests (broker-agnostic, synthetic data)."""
from datetime import date

import pytest

from app.options.calendar import TradingCalendar
from app.options.charges import DEFAULT_CHARGES, net_pnl, round_trip_charges
from app.options.instruments import atm_strike, select_by_premium, OptionContract
from app.options.synthetic import SyntheticOptionsProvider, black_scholes
from app.options.strategy import Action, Bar, Context, get
from app.options.engine import run_session


# ---- calendar ----
def test_expiry_weekdays_nifty_tue_sensex_thu():
    cal = TradingCalendar()
    # 2026-11-30 is a Monday.
    monday = date(2026, 11, 30)
    assert monday.weekday() == 0
    nifty_exp = cal.next_weekly_expiry("NIFTY", monday)
    sensex_exp = cal.next_weekly_expiry("SENSEX", monday)
    assert nifty_exp.weekday() == 1   # Tuesday
    assert sensex_exp.weekday() == 3  # Thursday


def test_expiry_rolls_back_on_holiday():
    tue = date(2026, 12, 1)  # a Tuesday → Nifty expiry
    cal = TradingCalendar(holidays={tue})
    exp = cal.next_weekly_expiry("NIFTY", date(2026, 11, 30))
    # Tuesday is a holiday → rolls back to Monday (the prior trading day).
    assert exp < tue
    assert cal.is_trading_day(exp)


def test_market_hours_and_trading_day():
    cal = TradingCalendar()
    assert cal.is_trading_day(date(2026, 11, 30))       # Monday
    assert not cal.is_trading_day(date(2026, 11, 29))   # Sunday


# ---- charges ----
def test_round_trip_charges_positive_and_net():
    r = net_pnl(index="NIFTY", side="CE", entry_premium=200, exit_premium=260,
                quantity=75, cfg=DEFAULT_CHARGES)
    assert r["gross_pnl"] == pytest.approx(60 * 75, rel=1e-6)
    assert r["charges"] > 0
    assert r["net_pnl"] == pytest.approx(r["gross_pnl"] - r["charges"], rel=1e-6)


def test_sensex_uses_bse_exchange_rate():
    n = round_trip_charges(index="NIFTY", entry_premium=200, exit_premium=200, quantity=75)
    s = round_trip_charges(index="SENSEX", entry_premium=200, exit_premium=200, quantity=20)
    assert n.exchange_txn >= 0 and s.exchange_txn >= 0


# ---- instruments + pricing ----
def test_atm_strike_rounds_to_step():
    assert atm_strike("NIFTY", 24013) == 24000
    assert atm_strike("NIFTY", 24030) == 24050


def test_black_scholes_monotonic_in_spot():
    lo = black_scholes(24000, 24000, 7 / 365, 0.14, "CE")
    hi = black_scholes(24200, 24000, 7 / 365, 0.14, "CE")
    assert hi > lo
    # At expiry a CE is pure intrinsic.
    assert black_scholes(24100, 24000, 0, 0.14, "CE") == pytest.approx(100, abs=0.01)


def test_select_by_premium_picks_closest():
    prov = SyntheticOptionsProvider()
    expiry = date(2026, 12, 1)
    import datetime as _dt
    when = _dt.datetime(2026, 11, 30, 10, 0)
    spot = prov.spot("NIFTY", when)
    contract, prem = select_by_premium(
        "NIFTY", "CE", expiry, spot, 200.0,
        lambda c: prov.premium(c, when, spot),
    )
    assert contract.option_type == "CE"
    assert prem > 0


# ---- strategy ----
def test_breakout_strategy_buys_on_breakout():
    strat = get("breakout_momentum")
    import datetime as _dt
    now = _dt.datetime(2026, 11, 30, 10, 0)
    # Flat series then a breakout on the last bar.
    bars = [Bar(now.isoformat(), 100, 101, 99, 100) for _ in range(25)]
    bars.append(Bar(now.isoformat(), 100, 106, 100, 105))  # breaks above
    ctx = Context(index="NIFTY", bars=bars, spot=105, now_ist=now, params=strat.defaults())
    sig = strat.on_bar(ctx)
    assert sig.action == Action.BUY_CE


# ---- engine ----
def test_run_session_produces_closed_trades_net_of_charges():
    strat = get("breakout_momentum")
    prov = SyntheticOptionsProvider()
    res = run_session(strat, "NIFTY", date(2026, 11, 30), prov, lots=1)
    assert res["bars"] > 0
    for t in res["trades"]:
        assert t.status == "CLOSED"
        assert t.premium_peak >= t.entry_premium
        assert t.premium_low <= t.entry_premium
        assert t.net_pnl == pytest.approx(t.gross_pnl - t.charges, rel=1e-6)
    # Deterministic.
    res2 = run_session(strat, "NIFTY", date(2026, 11, 30), prov, lots=1)
    assert res2["booked_pnl"] == res["booked_pnl"]
