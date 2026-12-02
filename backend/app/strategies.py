"""Strategy library.

Each strategy is a pure function that takes an OHLCV DataFrame and its parameters
and returns a target-position array: 1 = want to be long, 0 = want to be flat
(this engine is long/flat only). The backtester turns these targets into trades
and applies risk management (stop-loss / take-profit / commission).

All strategies here are standard, widely-documented technical approaches
(moving-average crossovers, RSI mean reversion, MACD, Bollinger Bands, Donchian
breakout). They are reference implementations, not trading advice.

References (free, public):
  - Investopedia technical-indicator articles (SMA, EMA, RSI, MACD, Bollinger).
  - "Technical Analysis of the Financial Markets", J. Murphy (concepts).
  - ta-lib / pandas-ta indicator formulas (re-implemented here with pandas).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd


# ---------- indicators ----------
def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=max(int(period), 1), min_periods=1).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=max(int(period), 1), adjust=False).mean()


def rsi(series: pd.Series, period: int) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(50)


def macd(series: pd.Series, fast: int, slow: int, signal: int):
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = macd_line.ewm(span=max(int(signal), 1), adjust=False).mean()
    return macd_line, signal_line


def bollinger(series: pd.Series, period: int, num_std: float):
    mid = sma(series, period)
    std = series.rolling(window=max(int(period), 1), min_periods=1).std(ddof=0)
    upper = mid + num_std * std
    lower = mid - num_std * std
    return lower, mid, upper


# ---------- strategies: df -> target position array (0/1) ----------
def _sma_crossover(df: pd.DataFrame, p: dict) -> np.ndarray:
    fast = sma(df["close"], p["fast_period"])
    slow = sma(df["close"], p["slow_period"])
    return (fast > slow).astype(int).to_numpy()


def _ema_crossover(df: pd.DataFrame, p: dict) -> np.ndarray:
    fast = ema(df["close"], p["fast_period"])
    slow = ema(df["close"], p["slow_period"])
    return (fast > slow).astype(int).to_numpy()


def _rsi_reversion(df: pd.DataFrame, p: dict) -> np.ndarray:
    r = rsi(df["close"], p["rsi_period"])
    pos = np.zeros(len(df), dtype=int)
    holding = 0
    oversold, exit_level = p["oversold"], p["exit_level"]
    vals = r.to_numpy()
    for i in range(len(vals)):
        if holding == 0 and vals[i] < oversold:
            holding = 1
        elif holding == 1 and vals[i] > exit_level:
            holding = 0
        pos[i] = holding
    return pos


def _macd_cross(df: pd.DataFrame, p: dict) -> np.ndarray:
    line, sig = macd(df["close"], p["fast_period"], p["slow_period"], p["signal_period"])
    return (line > sig).astype(int).to_numpy()


def _bollinger_reversion(df: pd.DataFrame, p: dict) -> np.ndarray:
    lower, mid, _ = bollinger(df["close"], p["period"], p["num_std"])
    pos = np.zeros(len(df), dtype=int)
    holding = 0
    close = df["close"].to_numpy()
    lo, md = lower.to_numpy(), mid.to_numpy()
    for i in range(len(close)):
        if holding == 0 and close[i] < lo[i]:
            holding = 1
        elif holding == 1 and close[i] >= md[i]:
            holding = 0
        pos[i] = holding
    return pos


def _donchian_breakout(df: pd.DataFrame, p: dict) -> np.ndarray:
    entry = df["high"].rolling(p["entry_period"], min_periods=1).max().shift(1)
    exit_ = df["low"].rolling(p["exit_period"], min_periods=1).min().shift(1)
    pos = np.zeros(len(df), dtype=int)
    holding = 0
    close = df["close"].to_numpy()
    e, x = entry.to_numpy(), exit_.to_numpy()
    for i in range(len(close)):
        if holding == 0 and not np.isnan(e[i]) and close[i] > e[i]:
            holding = 1
        elif holding == 1 and not np.isnan(x[i]) and close[i] < x[i]:
            holding = 0
        pos[i] = holding
    return pos


@dataclass
class ParamSpec:
    key: str
    label: str
    type: str          # "int" | "float"
    default: float
    min: float
    max: float
    step: float = 1
    optimize: list[float] = field(default_factory=list)  # grid values for the optimizer


@dataclass
class StrategyDef:
    key: str
    label: str
    description: str
    params: list[ParamSpec]
    fn: Callable[[pd.DataFrame, dict], np.ndarray]


REGISTRY: dict[str, StrategyDef] = {
    "sma_crossover": StrategyDef(
        "sma_crossover", "SMA Crossover",
        "Go long when the fast simple moving average is above the slow one. A classic trend-following strategy.",
        [
            ParamSpec("fast_period", "Fast SMA", "int", 10, 2, 100, 1, [5, 10, 15, 20]),
            ParamSpec("slow_period", "Slow SMA", "int", 30, 5, 300, 1, [30, 50, 100, 200]),
        ],
        _sma_crossover,
    ),
    "ema_crossover": StrategyDef(
        "ema_crossover", "EMA Crossover",
        "Like SMA crossover but using exponential moving averages, which react faster to recent price.",
        [
            ParamSpec("fast_period", "Fast EMA", "int", 12, 2, 100, 1, [8, 12, 20, 26]),
            ParamSpec("slow_period", "Slow EMA", "int", 26, 5, 300, 1, [26, 50, 100, 200]),
        ],
        _ema_crossover,
    ),
    "rsi_reversion": StrategyDef(
        "rsi_reversion", "RSI Mean Reversion",
        "Buy when RSI is oversold and exit when it recovers above the exit level. A mean-reversion strategy.",
        [
            ParamSpec("rsi_period", "RSI period", "int", 14, 2, 50, 1, [7, 14, 21]),
            ParamSpec("oversold", "Oversold entry", "int", 30, 5, 50, 1, [20, 25, 30, 35]),
            ParamSpec("exit_level", "Exit level", "int", 55, 30, 90, 1, [50, 55, 60, 70]),
        ],
        _rsi_reversion,
    ),
    "macd": StrategyDef(
        "macd", "MACD Crossover",
        "Go long when the MACD line crosses above its signal line. Momentum strategy.",
        [
            ParamSpec("fast_period", "Fast EMA", "int", 12, 2, 100, 1, [8, 12, 15]),
            ParamSpec("slow_period", "Slow EMA", "int", 26, 5, 200, 1, [21, 26, 34]),
            ParamSpec("signal_period", "Signal EMA", "int", 9, 2, 50, 1, [7, 9, 12]),
        ],
        _macd_cross,
    ),
    "bollinger_reversion": StrategyDef(
        "bollinger_reversion", "Bollinger Band Reversion",
        "Buy when price closes below the lower Bollinger band and exit at the middle band. Mean reversion.",
        [
            ParamSpec("period", "Period", "int", 20, 5, 100, 1, [10, 20, 30]),
            ParamSpec("num_std", "Std devs", "float", 2.0, 0.5, 4, 0.1, [1.5, 2.0, 2.5]),
        ],
        _bollinger_reversion,
    ),
    "donchian_breakout": StrategyDef(
        "donchian_breakout", "Donchian Breakout",
        "Go long on a breakout above the N-day high; exit on a break below the M-day low. Turtle-style trend following.",
        [
            ParamSpec("entry_period", "Entry high (days)", "int", 20, 3, 200, 1, [20, 40, 55]),
            ParamSpec("exit_period", "Exit low (days)", "int", 10, 2, 100, 1, [10, 20, 30]),
        ],
        _donchian_breakout,
    ),
}


def list_strategies() -> list[dict]:
    out = []
    for s in REGISTRY.values():
        out.append(
            {
                "key": s.key,
                "label": s.label,
                "description": s.description,
                "params": [
                    {
                        "key": p.key, "label": p.label, "type": p.type,
                        "default": p.default, "min": p.min, "max": p.max, "step": p.step,
                    }
                    for p in s.params
                ],
            }
        )
    return out


def get_strategy(key: str) -> StrategyDef:
    if key not in REGISTRY:
        raise KeyError(f"Unknown strategy '{key}'. Valid: {sorted(REGISTRY)}")
    return REGISTRY[key]


def resolve_params(key: str, params: dict | None) -> dict:
    """Fill defaults and coerce types for a strategy's params."""
    sdef = get_strategy(key)
    params = params or {}
    resolved = {}
    for p in sdef.params:
        raw = params.get(p.key, p.default)
        resolved[p.key] = int(raw) if p.type == "int" else float(raw)
    return resolved


def generate_signals(key: str, df: pd.DataFrame, params: dict) -> np.ndarray:
    return get_strategy(key).fn(df, params)
