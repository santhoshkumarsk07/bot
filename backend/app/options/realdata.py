"""Real market-data options provider.

Drives the options engine with genuine market data (paper money only):

  * Index path — real **5-minute** OHLC from Yahoo Finance for recent dates
    (actual intraday microstructure), falling back to real **daily** OHLC bridged
    across the session for older dates, and to the deterministic synthetic path
    only if the network/source is unavailable.
  * Implied vol — real **India VIX** (^INDIAVIX) for the date, so option premiums
    expand and contract with the actual volatility regime.
  * Premiums — Black–Scholes on the real spot + real IV (index options are
    European). True historical option premiums are not available free, so the
    premium is reconstructed from real spot and real IV rather than invented.

Exposes the same interface as SyntheticOptionsProvider so `active_provider()`
can swap it in. Each day reports its real source via `day_source(index, date)`.
"""
from __future__ import annotations

import time as _time
from datetime import date, datetime, timedelta

import numpy as np

from .calendar import IST
from .instruments import OptionContract, index_spec
from .synthetic import MINUTES_PER_SESSION, SyntheticOptionsProvider, black_scholes, _seed

try:
    import yfinance as yf
    _YF = True
except Exception:  # pragma: no cover
    _YF = False

INDEX_TICKER = {"NIFTY": "^NSEI", "SENSEX": "^BSESN"}
VIX_TICKER = "^INDIAVIX"            # India VIX (Nifty IV); used as the IV proxy for both
_CACHE_TTL = 1800                   # 30 min in-memory cache


class RealOptionsProvider:
    def __init__(self):
        self._synth = SyntheticOptionsProvider()
        self._daily_cache: dict[str, tuple[float, dict]] = {}
        self._intra_cache: dict[str, tuple[float, dict]] = {}
        self._vix_cache: tuple[float, dict] | None = None
        self._src: dict[tuple[str, str], str] = {}

    # ---------- raw fetches (cached) ----------
    def _daily(self, index: str) -> dict[date, tuple[float, float, float, float]]:
        """{date: (o,h,l,c)} of real daily bars, ~1y."""
        tkr = INDEX_TICKER.get(index.upper())
        if not (_YF and tkr):
            return {}
        hit = self._daily_cache.get(index.upper())
        if hit and _time.time() - hit[0] < _CACHE_TTL:
            return hit[1]
        out: dict[date, tuple] = {}
        try:
            df = yf.download(tkr, period="1y", interval="1d", progress=False,
                             auto_adjust=True, threads=False)
            if df is not None and not df.empty:
                if df.columns.nlevels > 1:
                    df.columns = df.columns.get_level_values(0)
                df = df.dropna(subset=["Close"])
                for ts, row in df.iterrows():
                    out[ts.date()] = (float(row["Open"]), float(row["High"]),
                                      float(row["Low"]), float(row["Close"]))
        except Exception:
            pass
        self._daily_cache[index.upper()] = (_time.time(), out)
        return out

    def _intraday(self, index: str) -> dict[date, list[tuple[float, float, float, float]]]:
        """{date: [(o,h,l,c) per 5-min bar]} of real intraday bars (~last 60 days)."""
        tkr = INDEX_TICKER.get(index.upper())
        if not (_YF and tkr):
            return {}
        hit = self._intra_cache.get(index.upper())
        if hit and _time.time() - hit[0] < _CACHE_TTL:
            return hit[1]
        out: dict[date, list[tuple]] = {}
        try:
            df = yf.download(tkr, period="60d", interval="5m", progress=False,
                             auto_adjust=True, threads=False)
            if df is not None and not df.empty:
                if df.columns.nlevels > 1:
                    df.columns = df.columns.get_level_values(0)
                df = df.dropna(subset=["Close"])
                for ts, row in df.iterrows():
                    # Convert to IST via a fixed offset (no tz database needed).
                    ts_utc = ts.tz_convert("UTC") if ts.tzinfo else ts.tz_localize("UTC")
                    ist = ts_utc.to_pydatetime().replace(tzinfo=None) + timedelta(minutes=330)
                    minute = (ist.hour - 9) * 60 + (ist.minute - 15)
                    if 0 <= minute < MINUTES_PER_SESSION:
                        out.setdefault(ist.date(), []).append(
                            (float(row["Open"]), float(row["High"]),
                             float(row["Low"]), float(row["Close"])))
        except Exception:
            pass
        self._intra_cache[index.upper()] = (_time.time(), out)
        return out

    def _vix_on(self, d: date) -> float | None:
        """Real India VIX (as a decimal, e.g. 0.16) on/just before date d."""
        if not _YF:
            return None
        if not (self._vix_cache and _time.time() - self._vix_cache[0] < _CACHE_TTL):
            series: dict[date, float] = {}
            try:
                df = yf.download(VIX_TICKER, period="1y", interval="1d", progress=False,
                                 auto_adjust=True, threads=False)
                if df is not None and not df.empty:
                    if df.columns.nlevels > 1:
                        df.columns = df.columns.get_level_values(0)
                    df = df.dropna(subset=["Close"])
                    series = {ts.date(): float(row["Close"]) for ts, row in df.iterrows()}
            except Exception:
                series = {}
            self._vix_cache = (_time.time(), series)
        series = self._vix_cache[1]
        if not series:
            return None
        cand = [k for k in series if k <= d]
        key = max(cand) if cand else min(series)
        return series[key] / 100.0

    # ---------- interface (matches SyntheticOptionsProvider) ----------
    def _day_path(self, index: str, d: date) -> np.ndarray:
        index = index.upper()
        intra = self._intraday(index).get(d)
        if intra:
            self._src[(index, d.isoformat())] = "real_intraday"
            return self._path_from_5m(intra)
        daily = self._daily(index).get(d)
        if daily:
            self._src[(index, d.isoformat())] = "real_daily"
            return self._bridge(index, d, *daily)
        self._src[(index, d.isoformat())] = "synthetic"
        return self._synth._day_path(index, d)

    def day_source(self, index: str, d: date) -> str:
        key = (index.upper(), d.isoformat())
        if key not in self._src:
            self._day_path(index, d)
        return self._src.get(key, "synthetic")

    def _path_from_5m(self, bars: list[tuple[float, float, float, float]]) -> np.ndarray:
        """Expand real 5-min (o,h,l,c) bars to a 375-minute path so that each
        5-minute engine bar reproduces the real O/H/L/C exactly."""
        path = np.empty(MINUTES_PER_SESSION, dtype=float)
        last = bars[-1][3]
        for i in range(MINUTES_PER_SESSION):
            b = i // 5
            if b < len(bars):
                o, h, l, c = bars[b]
                path[i] = (o, h, l, c, c)[i % 5]
            else:
                path[i] = last
        return np.round(path, 2)

    def _bridge(self, index: str, d: date, o: float, h: float, l: float, c: float) -> np.ndarray:
        """Brownian bridge from real open to real close, scaled to the real daily
        range, seeded deterministically so a date always replays identically."""
        n = MINUTES_PER_SESSION
        rng = np.random.default_rng(_seed(index, d.isoformat(), "real"))
        t = np.linspace(0, 1, n)
        w = np.cumsum(rng.normal(0, 1, n))
        w = w - t * w[-1]                       # pin both ends to 0
        ptp = float(w.max() - w.min()) or 1.0
        scale = (h - l) / ptp * 0.8
        path = o + (c - o) * t + scale * w
        path = np.clip(path, l, h)
        path[0], path[-1] = o, c
        return np.round(path, 2)

    def spot(self, index: str, when: datetime | None = None) -> float:
        when = when or datetime.now(IST)
        if when.tzinfo is None:
            when = when.replace(tzinfo=IST)
        when = when.astimezone(IST)
        path = self._day_path(index, when.date())
        minute = (when.hour - 9) * 60 + (when.minute - 15)
        minute = max(0, min(MINUTES_PER_SESSION - 1, minute))
        return float(path[minute])

    def _iv(self, index: str, when: datetime) -> float:
        v = self._vix_on(when.date())
        from .synthetic import BASE_VOL
        return v if v and v > 0.01 else BASE_VOL.get(index.upper(), 0.15)

    def premium(self, contract: OptionContract, when: datetime | None = None,
                spot: float | None = None) -> float:
        when = when or datetime.now(IST)
        if when.tzinfo is None:
            when = when.replace(tzinfo=IST)
        when = when.astimezone(IST)
        if spot is None:
            spot = self.spot(contract.index, when)
        t = self._synth._t_years(contract.expiry, when)
        return black_scholes(spot, contract.strike, t, self._iv(contract.index, when),
                             contract.option_type)

    def option_chain(self, index: str, expiry: date, when: datetime | None = None,
                     depth: int = 15) -> dict:
        from .instruments import strike_range
        when = when or datetime.now(IST)
        spot = self.spot(index, when)
        rows = []
        for strike in strike_range(index, spot, depth):
            ce = OptionContract(index.upper(), expiry, strike, "CE")
            pe = OptionContract(index.upper(), expiry, strike, "PE")
            rows.append({"strike": strike, "ce": self.premium(ce, when, spot),
                         "pe": self.premium(pe, when, spot)})
        return {"index": index.upper(), "spot": round(spot, 2), "expiry": expiry.isoformat(),
                "lot_size": index_spec(index).lot_size, "chain": rows}
