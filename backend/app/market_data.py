"""Market data provider.

Primary source: Yahoo Finance via `yfinance` — free, no API key, covers NSE/BSE
(e.g. ^NSEI, RELIANCE.NS) and global symbols (AAPL, BTC-USD). Results are cached
in-memory with a short TTL. If the network/source is unavailable, a deterministic
seeded synthetic series is returned so the app still works offline (clearly
flagged via `source`).
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

try:
    import yfinance as yf

    _YF_AVAILABLE = True
except Exception:  # pragma: no cover
    _YF_AVAILABLE = False


# Friendly aliases -> Yahoo Finance tickers.
SYMBOL_ALIASES = {
    "NIFTY": "^NSEI",
    "NIFTY50": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "FINNIFTY": "^CNXFIN",
    "SENSEX": "^BSESN",
    "NASDAQ": "^IXIC",
    "SP500": "^GSPC",
    "DOW": "^DJI",
}

_CACHE: dict[str, tuple[float, pd.DataFrame]] = {}
_CACHE_TTL_SECONDS = 300


@dataclass
class PriceData:
    symbol: str          # original requested symbol
    resolved: str        # Yahoo ticker actually used
    source: str          # "yfinance" | "synthetic"
    dates: list[str]
    close: np.ndarray
    high: np.ndarray
    low: np.ndarray
    open: np.ndarray
    volume: np.ndarray


def resolve_symbol(symbol: str) -> str:
    key = symbol.strip().upper()
    return SYMBOL_ALIASES.get(key, symbol.strip())


def _seed_for_symbol(symbol: str) -> int:
    return int(hashlib.sha256(symbol.upper().encode()).hexdigest()[:8], 16)


def _synthetic(symbol: str, days: int) -> PriceData:
    rng = np.random.default_rng(_seed_for_symbol(symbol))
    start = 100.0 + float(rng.integers(0, 400))
    drift = rng.normal(0.0004, 0.0003)
    vol = 0.012 + rng.random() * 0.02
    shocks = rng.normal(drift, vol, size=days)
    close = np.round(start * np.exp(np.cumsum(shocks)), 2)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    intraday = close * (1 + rng.normal(0, 0.004, size=days))
    high = np.round(np.maximum(close, intraday) * (1 + np.abs(rng.normal(0, 0.003, days))), 2)
    low = np.round(np.minimum(close, intraday) * (1 - np.abs(rng.normal(0, 0.003, days))), 2)
    open_ = np.round(np.concatenate([[close[0]], close[:-1]]), 2)
    volume = rng.integers(1_000_000, 5_000_000, size=days).astype(float)
    return PriceData(
        symbol=symbol.upper(), resolved=symbol.upper(), source="synthetic",
        dates=[d.strftime("%Y-%m-%d") for d in idx],
        close=close, high=high, low=low, open=open_, volume=volume,
    )


def _period_for_days(days: int) -> str:
    if days <= 7:
        return "5d"
    if days <= 31:
        return "1mo"
    if days <= 95:
        return "3mo"
    if days <= 185:
        return "6mo"
    if days <= 370:
        return "1y"
    if days <= 740:
        return "2y"
    if days <= 1850:
        return "5y"
    return "10y"


def _fetch_yf(resolved: str, days: int) -> pd.DataFrame | None:
    now = time.time()
    cache_key = f"{resolved}:{_period_for_days(days)}"
    cached = _CACHE.get(cache_key)
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]
    try:
        df = yf.download(
            resolved,
            period=_period_for_days(days),
            interval="1d",
            progress=False,
            auto_adjust=True,
            threads=False,
        )
    except Exception:
        return None
    if df is None or df.empty:
        return None
    if df.columns.nlevels > 1:
        df.columns = df.columns.get_level_values(0)
    df = df.dropna(subset=["Close"])
    if df.empty:
        return None
    _CACHE[cache_key] = (now, df)
    return df


def get_price_data(symbol: str, days: int, allow_synthetic: bool = True) -> PriceData:
    resolved = resolve_symbol(symbol)
    if _YF_AVAILABLE:
        df = _fetch_yf(resolved, days)
        if df is not None:
            df = df.tail(days)
            return PriceData(
                symbol=symbol.upper(),
                resolved=resolved,
                source="yfinance",
                dates=[d.strftime("%Y-%m-%d") for d in df.index],
                close=np.round(df["Close"].to_numpy(dtype=float), 2),
                high=np.round(df["High"].to_numpy(dtype=float), 2),
                low=np.round(df["Low"].to_numpy(dtype=float), 2),
                open=np.round(df["Open"].to_numpy(dtype=float), 2),
                volume=df["Volume"].to_numpy(dtype=float)
                if "Volume" in df
                else np.zeros(len(df)),
            )
    if not allow_synthetic:
        raise ValueError(
            f"Live data for '{symbol}' is unavailable and synthetic data is disabled."
        )
    return _synthetic(symbol, days)


def get_last_price(symbol: str) -> dict:
    data = get_price_data(symbol, days=7)
    return {
        "symbol": data.symbol,
        "resolved": data.resolved,
        "source": data.source,
        "price": float(data.close[-1]),
        "as_of": data.dates[-1],
    }


# ---- OHLC candles for charting (daily + intraday) ----
# yfinance range caps per interval; we pick a sensible default window.
_INTERVAL_PERIOD = {
    "1m": "7d", "2m": "5d", "5m": "60d", "15m": "60d", "30m": "60d",
    "60m": "730d", "1h": "730d", "1d": "2y", "1wk": "5y", "1mo": "10y",
}
_INTRADAY = {"1m", "2m", "5m", "15m", "30m", "60m", "1h", "90m"}


def _candles_cache_key(resolved: str, interval: str, period: str) -> str:
    return f"candles:{resolved}:{interval}:{period}"


def _fetch_candles_df(resolved: str, interval: str, period: str):
    now = time.time()
    key = _candles_cache_key(resolved, interval, period)
    cached = _CACHE.get(key)
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]
    try:
        df = yf.download(resolved, period=period, interval=interval,
                         progress=False, auto_adjust=True, threads=False)
    except Exception:
        return None
    if df is None or df.empty:
        return None
    if df.columns.nlevels > 1:
        df.columns = df.columns.get_level_values(0)
    df = df.dropna(subset=["Close"])
    if df.empty:
        return None
    _CACHE[key] = (now, df)
    return df


def get_candles(symbol: str, interval: str = "1d", limit: int = 400) -> dict:
    """OHLC(V) candles for charting. Daily uses 'YYYY-MM-DD' time; intraday uses
    epoch seconds. Falls back to a synthetic series (flagged) when offline."""
    interval = interval if interval in _INTERVAL_PERIOD else "1d"
    resolved = resolve_symbol(symbol)
    period = _INTERVAL_PERIOD[interval]
    candles: list[dict] = []
    source = "synthetic"

    df = _fetch_candles_df(resolved, interval, period) if _YF_AVAILABLE else None
    if df is not None:
        source = "yfinance"
        tail = df.tail(limit)
        intraday = interval in _INTRADAY
        for ts, row in tail.iterrows():
            t = int(ts.timestamp()) if intraday else ts.strftime("%Y-%m-%d")
            candles.append({
                "time": t, "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2), "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "volume": float(row["Volume"]) if "Volume" in row and row["Volume"] == row["Volume"] else 0.0,
            })
    else:
        # Offline fallback: deterministic daily synthetic series.
        pd_data = _synthetic(symbol, min(limit, 250))
        for i, d in enumerate(pd_data.dates):
            candles.append({
                "time": d, "open": float(pd_data.open[i]), "high": float(pd_data.high[i]),
                "low": float(pd_data.low[i]), "close": float(pd_data.close[i]),
                "volume": float(pd_data.volume[i]),
            })

    return {
        "symbol": symbol.upper(), "resolved": resolved, "interval": interval,
        "source": source, "count": len(candles), "candles": candles,
    }
