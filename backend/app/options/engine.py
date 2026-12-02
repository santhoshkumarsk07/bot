"""Options paper engine.

Runs one trading session for one strategy variant against a data provider
(synthetic now, Dhan later), producing paper fills, net-of-charges P&L, and
rich trade records (premium & index peak/low, hold time, exit reason). The same
loop backs both intraday paper trading and single-day backtests; multi-day holds
are handled by carrying open positions across sessions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .calendar import IST
from .charges import ChargeConfig, DEFAULT_CHARGES, net_pnl
from .instruments import index_spec, select_by_premium
from .strategy import Action, Bar, Context, OptionStrategy


@dataclass
class OptionTrade:
    index: str
    option_type: str          # CE | PE
    strike: int
    expiry: str
    entry_time: str
    exit_time: str | None
    entry_premium: float
    exit_premium: float | None
    quantity: int
    index_at_entry: float
    index_at_exit: float | None
    premium_peak: float
    premium_low: float
    gross_pnl: float = 0.0
    charges: float = 0.0
    net_pnl: float = 0.0
    exit_reason: str = ""
    status: str = "OPEN"       # OPEN | CLOSED


def _minute_to_time(day: date, minute: int) -> datetime:
    return datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)


def run_session(
    strategy: OptionStrategy,
    index: str,
    day: date,
    provider,
    *,
    params: dict | None = None,
    lots: int = 1,
    expiry: date | None = None,
    charge_cfg: ChargeConfig = DEFAULT_CHARGES,
    interval_min: int | None = None,
) -> dict:
    """Simulate a session. Returns {trades, booked_pnl, signals}."""
    from .calendar import default_calendar

    params = {**strategy.defaults(), **(params or {})}
    interval_min = interval_min or strategy.TIMEFRAME_MIN
    lot_size = index_spec(index).lot_size
    qty = lots * lot_size
    expiry = expiry or default_calendar.next_weekly_expiry(index, day)

    # Build index candles for the day from the provider's per-minute path.
    raw = provider._day_path(index, day)
    bars: list[Bar] = []
    for i in range(0, len(raw), interval_min):
        chunk = raw[i:i + interval_min]
        if len(chunk) == 0:
            continue
        t = _minute_to_time(day, i)
        bars.append(Bar(t.isoformat(), float(chunk[0]), float(max(chunk)),
                        float(min(chunk)), float(chunk[-1])))

    trades: list[OptionTrade] = []
    open_trade: OptionTrade | None = None
    signals = 0

    for bi, bar in enumerate(bars):
        now = datetime.fromisoformat(bar.time)
        spot = bar.close

        current_premium = None
        if open_trade is not None:
            contract = _contract(index, expiry, open_trade.strike, open_trade.option_type)
            current_premium = provider.premium(contract, now, )
            open_trade.premium_peak = max(open_trade.premium_peak, current_premium)
            open_trade.premium_low = min(open_trade.premium_low, current_premium)

        ctx = Context(
            index=index, bars=bars[: bi + 1], spot=spot, now_ist=now, params=params,
            in_position=open_trade is not None,
            position_type=open_trade.option_type if open_trade else None,
            entry_premium=open_trade.entry_premium if open_trade else None,
            current_premium=current_premium,
        )
        sig = strategy.on_bar(ctx)
        if sig.action != Action.HOLD:
            signals += 1

        # EXIT
        if open_trade is not None and sig.action == Action.EXIT:
            _close(open_trade, current_premium, spot, bar.time, sig.reason, charge_cfg)
            trades.append(open_trade)
            open_trade = None
            continue

        # ENTRY (only when flat)
        if open_trade is None and sig.action in (Action.BUY_CE, Action.BUY_PE):
            opt_type = "CE" if sig.action == Action.BUY_CE else "PE"
            try:
                contract, prem = select_by_premium(
                    index, opt_type, expiry, spot, params.get("target_premium", 200),
                    lambda c: provider.premium(c, now, spot),
                )
            except ValueError:
                continue
            open_trade = OptionTrade(
                index=index, option_type=opt_type, strike=contract.strike,
                expiry=expiry.isoformat(), entry_time=bar.time, exit_time=None,
                entry_premium=prem, exit_premium=None, quantity=qty,
                index_at_entry=spot, index_at_exit=None,
                premium_peak=prem, premium_low=prem, exit_reason="",
            )

    # Square off any open intraday position at the last bar (spec: Ultimate exits same day).
    if open_trade is not None and bars:
        last = bars[-1]
        contract = _contract(index, expiry, open_trade.strike, open_trade.option_type)
        prem = provider.premium(contract, datetime.fromisoformat(last.time), last.close)
        _close(open_trade, prem, last.close, last.time, "session_end", charge_cfg)
        trades.append(open_trade)

    booked = round(sum(t.net_pnl for t in trades), 2)
    return {"trades": trades, "booked_pnl": booked, "signals": signals, "bars": len(bars)}


def _contract(index, expiry, strike, option_type):
    from .instruments import OptionContract

    return OptionContract(index.upper(), expiry, strike, option_type)


def _close(trade: OptionTrade, exit_premium, spot, when, reason, cfg):
    trade.exit_premium = exit_premium
    trade.index_at_exit = spot
    trade.exit_time = when
    trade.exit_reason = reason
    trade.status = "CLOSED"
    pnl = net_pnl(
        index=trade.index, side=trade.option_type,
        entry_premium=trade.entry_premium, exit_premium=exit_premium,
        quantity=trade.quantity, cfg=cfg,
    )
    trade.gross_pnl = pnl["gross_pnl"]
    trade.charges = pnl["charges"]
    trade.net_pnl = pnl["net_pnl"]
