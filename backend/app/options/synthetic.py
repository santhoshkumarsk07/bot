"""Synthetic options data provider.

Lets the whole engine run with no broker connection: it generates a deterministic
index price path and prices European index options with Black–Scholes, so strike
selection, paper fills and backtests all work offline. The Dhan adapter exposes
the same interface and replaces this once connected.

Index options (Nifty/Sensex) are European, so Black–Scholes is appropriate.
"""
from __future__ import annotations

import hashlib
import math
from datetime import date, datetime

import numpy as np

from .calendar import IST
from .instruments import OptionContract, index_spec

# Rough annualized implied-vol per index for the synthetic model (configurable).
BASE_VOL = {"NIFTY": 0.14, "SENSEX": 0.15}
RISK_FREE = 0.065
TRADING_DAYS = 252
MINUTES_PER_SESSION = 375  # 09:15–15:30


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def black_scholes(spot: float, strike: float, t_years: float, vol: float,
                  option_type: str, rate: float = RISK_FREE) -> float:
    """European option price. Falls back to intrinsic value at/again expiry."""
    option_type = option_type.upper()
    intrinsic = max(0.0, (spot - strike) if option_type == "CE" else (strike - spot))
    if t_years <= 1e-6 or vol <= 1e-6 or spot <= 0:
        return round(intrinsic, 2)
    d1 = (math.log(spot / strike) + (rate + 0.5 * vol * vol) * t_years) / (vol * math.sqrt(t_years))
    d2 = d1 - vol * math.sqrt(t_years)
    if option_type == "CE":
        price = spot * _norm_cdf(d1) - strike * math.exp(-rate * t_years) * _norm_cdf(d2)
    else:
        price = strike * math.exp(-rate * t_years) * _norm_cdf(-d2) - spot * _norm_cdf(-d1)
    return round(max(price, intrinsic), 2)


def _seed(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


class SyntheticOptionsProvider:
    """Deterministic index + option data, keyed by trading date."""

    def __init__(self, base_level: dict[str, float] | None = None):
        self.base_level = base_level or {"NIFTY": 24000.0, "SENSEX": 79000.0}

    # ---- index spot path for a given day (per-minute) ----
    def _day_path(self, index: str, d: date) -> np.ndarray:
        rng = np.random.default_rng(_seed(index, d.isoformat()))
        start = self.base_level.get(index.upper(), 20000.0)
        # slight overnight gap + intraday random walk
        start *= 1 + rng.normal(0, 0.004)
        vol = BASE_VOL.get(index.upper(), 0.15) / math.sqrt(TRADING_DAYS * MINUTES_PER_SESSION)
        steps = rng.normal(0, vol, MINUTES_PER_SESSION)
        path = start * np.exp(np.cumsum(steps))
        return np.round(path, 2)

    def spot(self, index: str, when: datetime | None = None) -> float:
        when = (when or datetime.now(IST))
        if when.tzinfo is None:
            when = when.replace(tzinfo=IST)
        when = when.astimezone(IST)
        path = self._day_path(index, when.date())
        minute = (when.hour - 9) * 60 + (when.minute - 15)
        minute = max(0, min(MINUTES_PER_SESSION - 1, minute))
        return float(path[minute])

    def _t_years(self, expiry: date, when: datetime) -> float:
        # Approximate: days to expiry (expiry closes ~15:30).
        exp_dt = datetime(expiry.year, expiry.month, expiry.day, 15, 30, tzinfo=IST)
        seconds = (exp_dt - when).total_seconds()
        return max(seconds / (365 * 24 * 3600), 0.0)

    def premium(self, contract: OptionContract, when: datetime | None = None,
                spot: float | None = None) -> float:
        when = when or datetime.now(IST)
        if when.tzinfo is None:
            when = when.replace(tzinfo=IST)
        if spot is None:
            spot = self.spot(contract.index, when)
        t = self._t_years(contract.expiry, when.astimezone(IST))
        vol = BASE_VOL.get(contract.index.upper(), 0.15)
        return black_scholes(spot, contract.strike, t, vol, contract.option_type)

    def option_chain(self, index: str, expiry: date, when: datetime | None = None,
                     depth: int = 15) -> list[dict]:
        from .instruments import strike_range

        when = when or datetime.now(IST)
        spot = self.spot(index, when)
        rows = []
        for strike in strike_range(index, spot, depth):
            ce = OptionContract(index.upper(), expiry, strike, "CE")
            pe = OptionContract(index.upper(), expiry, strike, "PE")
            rows.append({
                "strike": strike,
                "ce": self.premium(ce, when, spot),
                "pe": self.premium(pe, when, spot),
            })
        return {"index": index.upper(), "spot": spot, "expiry": expiry.isoformat(),
                "lot_size": index_spec(index).lot_size, "chain": rows}
