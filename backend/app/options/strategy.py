"""Options strategy plug-in interface.

A strategy declares its identity, family, instruments, timeframe and a parameter
schema (so the UI auto-builds its form). It receives market context and returns a
Signal — BUY_CE / BUY_PE / EXIT / HOLD with an optional target/stop and a short
human reason. It NEVER places orders; the engine handles strike selection by
premium, fills, charges, logging and (later) live orders.

Ship exactly one example strategy; the user writes the rest as drop-in files.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable


class Action(str, Enum):
    BUY_CE = "BUY_CE"
    BUY_PE = "BUY_PE"
    EXIT = "EXIT"
    HOLD = "HOLD"


class Family(str, Enum):
    INDEX_OPTIONS = "index_options"   # many trades, can hold across days
    ULTIMATE = "ultimate_options"     # intraday, exit same day
    ZONE = "zone_options"             # fewer, filtered trades


@dataclass
class Signal:
    action: Action
    reason: str = ""
    target_premium: float | None = None   # absolute exit target on premium
    stop_premium: float | None = None     # absolute stop on premium


@dataclass
class ParamSpec:
    key: str
    label: str
    type: str                # "int" | "float" | "bool" | "time" | "enum"
    default: object
    min: float | None = None
    max: float | None = None
    step: float = 1
    choices: list | None = None


@dataclass
class Bar:
    time: str                # ISO
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class Context:
    """Everything a strategy sees for one evaluation."""
    index: str
    bars: list[Bar]              # index candles up to and including 'now'
    spot: float
    now_ist: object             # datetime in IST
    params: dict
    in_position: bool = False
    position_type: str | None = None   # "CE" | "PE" | None
    entry_premium: float | None = None
    current_premium: float | None = None


class OptionStrategy:
    KEY: str = "base"
    NAME: str = "Base strategy"
    FAMILY: Family = Family.INDEX_OPTIONS
    INSTRUMENTS: tuple[str, ...] = ("NIFTY", "SENSEX")
    TIMEFRAME_MIN: int = 5
    PARAM_SCHEMA: list[ParamSpec] = []

    def defaults(self) -> dict:
        return {p.key: p.default for p in self.PARAM_SCHEMA}

    def on_bar(self, ctx: Context) -> Signal:  # pragma: no cover - abstract
        raise NotImplementedError


# ----------------------------------------------------------------------------
# Example strategy (the only one shipped) — proves the plumbing end to end.
# ----------------------------------------------------------------------------
class BreakoutMomentum(OptionStrategy):
    """Buy a CE when the index breaks above the recent N-bar high, a PE when it
    breaks below the recent N-bar low, within an entry window. Exit on target,
    stop, or (for intraday) the no-hold cutoff. Strike is chosen by target
    premium by the engine — this strategy only emits direction + reason.
    """

    KEY = "breakout_momentum"
    NAME = "Breakout Momentum"
    FAMILY = Family.ULTIMATE
    TIMEFRAME_MIN = 5
    PARAM_SCHEMA = [
        ParamSpec("lookback", "Breakout lookback (bars)", "int", 20, 3, 100),
        ParamSpec("target_premium", "Strike target premium (₹)", "float", 200, 20, 1000, 10),
        ParamSpec("target_pct", "Profit target %", "float", 40, 5, 500, 5),
        ParamSpec("stop_pct", "Stop-loss %", "float", 25, 5, 100, 5),
        ParamSpec("entry_from", "No entries before", "time", "09:30"),
        ParamSpec("no_entry_after", "No new entries after", "time", "14:30"),
    ]

    def on_bar(self, ctx: Context) -> Signal:
        p = ctx.params
        bars = ctx.bars
        if len(bars) < p["lookback"] + 1:
            return Signal(Action.HOLD, "warming up")

        # Manage an open position first (target / stop on premium).
        if ctx.in_position and ctx.entry_premium and ctx.current_premium is not None:
            change = (ctx.current_premium - ctx.entry_premium) / ctx.entry_premium * 100.0
            if change >= p["target_pct"]:
                return Signal(Action.EXIT, f"target hit (+{change:.0f}%)")
            if change <= -p["stop_pct"]:
                return Signal(Action.EXIT, f"stop hit ({change:.0f}%)")
            return Signal(Action.HOLD, "holding")

        # Entry window check.
        hhmm = ctx.now_ist.strftime("%H:%M")
        if hhmm < p["entry_from"] or hhmm > p["no_entry_after"]:
            return Signal(Action.HOLD, "outside entry window")

        window = bars[-(p["lookback"] + 1):-1]
        prior_high = max(b.high for b in window)
        prior_low = min(b.low for b in window)
        last = bars[-1]

        tgt_prem = p["target_premium"]
        if last.close > prior_high:
            return Signal(Action.BUY_CE, f"break above {prior_high:.0f}", None, None)
        if last.close < prior_low:
            return Signal(Action.BUY_PE, f"break below {prior_low:.0f}", None, None)
        return Signal(Action.HOLD, "no breakout")


REGISTRY: dict[str, OptionStrategy] = {}


def register(strategy: OptionStrategy) -> None:
    REGISTRY[strategy.KEY] = strategy


def get(key: str) -> OptionStrategy:
    if key not in REGISTRY:
        raise KeyError(f"Unknown options strategy '{key}'. Known: {sorted(REGISTRY)}")
    return REGISTRY[key]


def list_strategies() -> list[dict]:
    out = []
    for s in REGISTRY.values():
        out.append({
            "key": s.KEY, "name": s.NAME, "family": s.FAMILY.value,
            "instruments": list(s.INSTRUMENTS), "timeframe_min": s.TIMEFRAME_MIN,
            "params": [
                {"key": p.key, "label": p.label, "type": p.type, "default": p.default,
                 "min": p.min, "max": p.max, "step": p.step, "choices": p.choices}
                for p in s.PARAM_SCHEMA
            ],
        })
    return out


register(BreakoutMomentum())

# Register the full strategy library (16 more directional option-buying strategies).
# Imported last so the base interface above is fully defined first.
from . import strategy_library  # noqa: E402,F401
