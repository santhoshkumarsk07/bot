"""Index-option BUYING strategy library.

Sixteen distinct directional strategies (plus the shipped Breakout Momentum) that
emit BUY_CE on a bullish signal and BUY_PE on a bearish one. Each reuses a shared
base that manages the open position (premium target / stop) and the entry window,
so a strategy only implements its entry signal. Indicators are computed inline
from the index candles — no extra dependencies.

Every strategy buys options only (never sells), per the platform's hard rule.
Strike selection by target premium, fills, charges and exits are the engine's job.
"""
from __future__ import annotations

import math

from .strategy import Action, Family, OptionStrategy, ParamSpec, Signal, register


# ----------------------------- indicators -----------------------------
def _closes(bars):
    return [b.close for b in bars]


def _sma(vals, n):
    if len(vals) < n:
        return None
    return sum(vals[-n:]) / n


def _stdev(vals, n):
    if len(vals) < n:
        return None
    seg = vals[-n:]
    m = sum(seg) / n
    return math.sqrt(sum((v - m) ** 2 for v in seg) / n)


def _ema_series(vals, n):
    if len(vals) < 1:
        return []
    k = 2 / (n + 1)
    out = [vals[0]]
    for v in vals[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def _ema_last(vals, n):
    if len(vals) < n:
        return None
    return _ema_series(vals, n)[-1]


def _rsi(closes, n):
    if len(closes) < n + 1:
        return None
    gains = losses = 0.0
    for i in range(len(closes) - n, len(closes)):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    if losses == 0:
        return 100.0
    rs = (gains / n) / (losses / n)
    return 100.0 - 100.0 / (1.0 + rs)


def _atr(bars, n):
    if len(bars) < n + 1:
        return None
    trs = []
    for i in range(len(bars) - n, len(bars)):
        h, l, pc = bars[i].high, bars[i].low, bars[i - 1].close
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs) / n


def _vwap(bars):
    num = den = 0.0
    for b in bars:
        tp = (b.high + b.low + b.close) / 3
        v = b.volume or 1.0
        num += tp * v
        den += v
    return num / den if den else bars[-1].close


def _macd(closes, fast, slow, sig):
    if len(closes) < slow + sig:
        return None
    ef, es = _ema_series(closes, fast), _ema_series(closes, slow)
    line = [a - b for a, b in zip(ef, es)]
    return line[-1], _ema_last(line, sig), line[-2], _ema_last(line[:-1], sig)


def _supertrend_dirs(bars, period, mult):
    """Directions (+1 up / -1 down) per bar for a basic Supertrend."""
    if len(bars) < period + 1:
        return None
    dirs = []
    final_ub = final_lb = None
    prev_dir = 1
    for i in range(len(bars)):
        if i < period:
            dirs.append(1)
            continue
        atr = _atr(bars[: i + 1], period)
        hl2 = (bars[i].high + bars[i].low) / 2
        bub, blb = hl2 + mult * atr, hl2 - mult * atr
        close, pclose = bars[i].close, bars[i - 1].close
        final_ub = bub if (final_ub is None or bub < final_ub or pclose > final_ub) else final_ub
        final_lb = blb if (final_lb is None or blb > final_lb or pclose < final_lb) else final_lb
        d = prev_dir
        if close > (final_ub if prev_dir < 0 else final_ub):
            pass
        d = 1 if close > final_ub else -1 if close < final_lb else prev_dir
        dirs.append(d)
        prev_dir = d
    return dirs


# ----------------------------- shared base -----------------------------
def _common(target_premium=150, tp=40, sl=25, frm="09:30", to="14:45"):
    return [
        ParamSpec("target_premium", "Strike target premium (₹)", "float", target_premium, 20, 2000, 10),
        ParamSpec("target_pct", "Profit target %", "float", tp, 5, 500, 5),
        ParamSpec("stop_pct", "Stop-loss %", "float", sl, 5, 100, 5),
        ParamSpec("entry_from", "No entries before", "time", frm),
        ParamSpec("no_entry_after", "No new entries after", "time", to),
    ]


class _BuyBase(OptionStrategy):
    FAMILY = Family.ULTIMATE
    TIMEFRAME_MIN = 5

    def on_bar(self, ctx) -> Signal:
        p = ctx.params
        # Manage an open position on premium first.
        if ctx.in_position and ctx.entry_premium and ctx.current_premium is not None:
            ch = (ctx.current_premium - ctx.entry_premium) / ctx.entry_premium * 100.0
            if ch >= p["target_pct"]:
                return Signal(Action.EXIT, f"target hit (+{ch:.0f}%)")
            if ch <= -p["stop_pct"]:
                return Signal(Action.EXIT, f"stop hit ({ch:.0f}%)")
            return Signal(Action.HOLD, "holding")
        hhmm = ctx.now_ist.strftime("%H:%M")
        if hhmm < p["entry_from"] or hhmm > p["no_entry_after"]:
            return Signal(Action.HOLD, "outside entry window")
        act, reason = self.entry(ctx, p)
        return Signal(act or Action.HOLD, reason)

    def entry(self, ctx, p):  # -> (Action|None, reason)
        return None, ""


# ----------------------------- strategies -----------------------------
class OpeningRangeBreakout(_BuyBase):
    KEY, NAME = "opening_range_breakout", "Opening Range Breakout"
    PARAM_SCHEMA = _common() + [ParamSpec("or_bars", "Opening-range bars", "int", 3, 1, 12)]

    def entry(self, ctx, p):
        bars = ctx.bars
        nb = p["or_bars"]
        if len(bars) <= nb:
            return None, "forming opening range"
        orh = max(b.high for b in bars[:nb])
        orl = min(b.low for b in bars[:nb])
        c = bars[-1].close
        if c > orh:
            return Action.BUY_CE, f"break above OR {orh:.0f}"
        if c < orl:
            return Action.BUY_PE, f"break below OR {orl:.0f}"
        return None, "inside opening range"


class DonchianBreakout(_BuyBase):
    KEY, NAME = "donchian_breakout", "Donchian Channel Breakout"
    PARAM_SCHEMA = _common() + [ParamSpec("channel", "Channel length (bars)", "int", 20, 5, 100)]

    def entry(self, ctx, p):
        bars, n = ctx.bars, p["channel"]
        if len(bars) < n + 1:
            return None, "warming up"
        win = bars[-n - 1:-1]
        hi, lo, c = max(b.high for b in win), min(b.low for b in win), bars[-1].close
        if c > hi:
            return Action.BUY_CE, f"Donchian high {hi:.0f} broken"
        if c < lo:
            return Action.BUY_PE, f"Donchian low {lo:.0f} broken"
        return None, "within channel"


class EmaCrossover(_BuyBase):
    KEY, NAME = "ema_crossover", "EMA Crossover"
    FAMILY = Family.INDEX_OPTIONS
    PARAM_SCHEMA = _common() + [
        ParamSpec("fast", "Fast EMA", "int", 9, 2, 50),
        ParamSpec("slow", "Slow EMA", "int", 21, 5, 200),
    ]

    def entry(self, ctx, p):
        c = _closes(ctx.bars)
        f, s = _ema_last(c, p["fast"]), _ema_last(c, p["slow"])
        fp, sp = _ema_last(c[:-1], p["fast"]), _ema_last(c[:-1], p["slow"])
        if None in (f, s, fp, sp):
            return None, "warming up"
        if fp <= sp and f > s:
            return Action.BUY_CE, "EMA cross up"
        if fp >= sp and f < s:
            return Action.BUY_PE, "EMA cross down"
        return None, "no cross"


class EmaTrendPullback(_BuyBase):
    KEY, NAME = "ema_trend_pullback", "EMA Trend Pullback"
    FAMILY = Family.ZONE
    PARAM_SCHEMA = _common() + [
        ParamSpec("fast", "Fast EMA", "int", 20, 3, 60),
        ParamSpec("slow", "Slow EMA", "int", 50, 10, 200),
        ParamSpec("rsi_n", "RSI length", "int", 14, 3, 50),
        ParamSpec("pullback_rsi", "Pullback RSI", "float", 45, 20, 60, 1),
    ]

    def entry(self, ctx, p):
        c = _closes(ctx.bars)
        f, s = _ema_last(c, p["fast"]), _ema_last(c, p["slow"])
        r = _rsi(c, p["rsi_n"])
        if None in (f, s, r):
            return None, "warming up"
        if f > s and r <= p["pullback_rsi"]:
            return Action.BUY_CE, "uptrend pullback"
        if f < s and r >= 100 - p["pullback_rsi"]:
            return Action.BUY_PE, "downtrend pullback"
        return None, "no pullback"


class SupertrendFollow(_BuyBase):
    KEY, NAME = "supertrend_follow", "Supertrend Follow"
    PARAM_SCHEMA = _common() + [
        ParamSpec("period", "ATR period", "int", 10, 3, 50),
        ParamSpec("mult", "ATR multiplier", "float", 3, 1, 8, 0.5),
    ]

    def entry(self, ctx, p):
        dirs = _supertrend_dirs(ctx.bars, p["period"], p["mult"])
        if not dirs or len(dirs) < 2:
            return None, "warming up"
        if dirs[-2] < 0 and dirs[-1] > 0:
            return Action.BUY_CE, "Supertrend turned up"
        if dirs[-2] > 0 and dirs[-1] < 0:
            return Action.BUY_PE, "Supertrend turned down"
        return None, "trend unchanged"


class MacdCrossover(_BuyBase):
    KEY, NAME = "macd_crossover", "MACD Crossover"
    FAMILY = Family.INDEX_OPTIONS
    PARAM_SCHEMA = _common() + [
        ParamSpec("fast", "Fast", "int", 12, 3, 50),
        ParamSpec("slow", "Slow", "int", 26, 5, 100),
        ParamSpec("signal", "Signal", "int", 9, 2, 50),
    ]

    def entry(self, ctx, p):
        m = _macd(_closes(ctx.bars), p["fast"], p["slow"], p["signal"])
        if m is None:
            return None, "warming up"
        line, sig, pl, psig = m
        if None in (sig, psig):
            return None, "warming up"
        if pl <= psig and line > sig:
            return Action.BUY_CE, "MACD cross up"
        if pl >= psig and line < sig:
            return Action.BUY_PE, "MACD cross down"
        return None, "no cross"


class RsiMomentum(_BuyBase):
    KEY, NAME = "rsi_momentum", "RSI Momentum"
    PARAM_SCHEMA = _common() + [
        ParamSpec("rsi_n", "RSI length", "int", 14, 3, 50),
        ParamSpec("up", "Bull trigger", "float", 60, 50, 90, 1),
        ParamSpec("down", "Bear trigger", "float", 40, 10, 50, 1),
    ]

    def entry(self, ctx, p):
        c = _closes(ctx.bars)
        r, rp = _rsi(c, p["rsi_n"]), _rsi(c[:-1], p["rsi_n"])
        if None in (r, rp):
            return None, "warming up"
        if rp <= p["up"] and r > p["up"]:
            return Action.BUY_CE, f"RSI>{p['up']:.0f}"
        if rp >= p["down"] and r < p["down"]:
            return Action.BUY_PE, f"RSI<{p['down']:.0f}"
        return None, "no trigger"


class RsiReversion(_BuyBase):
    KEY, NAME = "rsi_reversion", "RSI Reversion"
    FAMILY = Family.ZONE
    PARAM_SCHEMA = _common(tp=35, sl=25) + [
        ParamSpec("rsi_n", "RSI length", "int", 14, 3, 50),
        ParamSpec("oversold", "Oversold", "float", 30, 5, 45, 1),
        ParamSpec("overbought", "Overbought", "float", 70, 55, 95, 1),
    ]

    def entry(self, ctx, p):
        r = _rsi(_closes(ctx.bars), p["rsi_n"])
        if r is None:
            return None, "warming up"
        if r <= p["oversold"]:
            return Action.BUY_CE, f"oversold {r:.0f}"
        if r >= p["overbought"]:
            return Action.BUY_PE, f"overbought {r:.0f}"
        return None, "neutral"


class BollingerBreakout(_BuyBase):
    KEY, NAME = "bollinger_breakout", "Bollinger Breakout"
    PARAM_SCHEMA = _common() + [
        ParamSpec("period", "Period", "int", 20, 5, 60),
        ParamSpec("num_std", "Std devs", "float", 2, 1, 4, 0.5),
    ]

    def entry(self, ctx, p):
        c = _closes(ctx.bars)
        mid, sd = _sma(c, p["period"]), _stdev(c, p["period"])
        if None in (mid, sd):
            return None, "warming up"
        close = c[-1]
        if close > mid + p["num_std"] * sd:
            return Action.BUY_CE, "above upper band"
        if close < mid - p["num_std"] * sd:
            return Action.BUY_PE, "below lower band"
        return None, "inside bands"


class BollingerReversion(_BuyBase):
    KEY, NAME = "bollinger_reversion", "Bollinger Reversion"
    FAMILY = Family.ZONE
    PARAM_SCHEMA = _common(tp=30, sl=22) + [
        ParamSpec("period", "Period", "int", 20, 5, 60),
        ParamSpec("num_std", "Std devs", "float", 2, 1, 4, 0.5),
    ]

    def entry(self, ctx, p):
        c = _closes(ctx.bars)
        mid, sd = _sma(c, p["period"]), _stdev(c, p["period"])
        if None in (mid, sd):
            return None, "warming up"
        close = c[-1]
        if close < mid - p["num_std"] * sd:
            return Action.BUY_CE, "snap back from lower band"
        if close > mid + p["num_std"] * sd:
            return Action.BUY_PE, "snap back from upper band"
        return None, "inside bands"


class VwapTrend(_BuyBase):
    KEY, NAME = "vwap_trend", "VWAP Trend"
    PARAM_SCHEMA = _common()

    def entry(self, ctx, p):
        bars = ctx.bars
        if len(bars) < 3:
            return None, "warming up"
        vw, vwp = _vwap(bars), _vwap(bars[:-1])
        c, pc = bars[-1].close, bars[-2].close
        if pc <= vwp and c > vw:
            return Action.BUY_CE, "crossed above VWAP"
        if pc >= vwp and c < vw:
            return Action.BUY_PE, "crossed below VWAP"
        return None, "no VWAP cross"


class VwapReversion(_BuyBase):
    KEY, NAME = "vwap_reversion", "VWAP Reversion"
    FAMILY = Family.ZONE
    PARAM_SCHEMA = _common(tp=30, sl=22) + [ParamSpec("band_pct", "Distance from VWAP %", "float", 0.4, 0.1, 3, 0.1)]

    def entry(self, ctx, p):
        bars = ctx.bars
        if len(bars) < 5:
            return None, "warming up"
        vw = _vwap(bars)
        dev = (bars[-1].close - vw) / vw * 100
        if dev <= -p["band_pct"]:
            return Action.BUY_CE, f"{dev:.1f}% below VWAP"
        if dev >= p["band_pct"]:
            return Action.BUY_PE, f"{dev:.1f}% above VWAP"
        return None, "near VWAP"


class AtrBreakout(_BuyBase):
    KEY, NAME = "atr_breakout", "ATR Breakout"
    PARAM_SCHEMA = _common() + [
        ParamSpec("period", "ATR / mean period", "int", 14, 3, 50),
        ParamSpec("mult", "ATR multiplier", "float", 1.5, 0.5, 5, 0.5),
    ]

    def entry(self, ctx, p):
        bars = ctx.bars
        a = _atr(bars, p["period"])
        ref = _sma(_closes(bars), p["period"])
        if None in (a, ref):
            return None, "warming up"
        close = bars[-1].close
        if close > ref + p["mult"] * a:
            return Action.BUY_CE, "ATR breakout up"
        if close < ref - p["mult"] * a:
            return Action.BUY_PE, "ATR breakout down"
        return None, "no expansion"


class MomentumBurst(_BuyBase):
    KEY, NAME = "momentum_burst", "Momentum Burst"
    PARAM_SCHEMA = _common() + [
        ParamSpec("lookback", "Lookback (bars)", "int", 6, 2, 40),
        ParamSpec("thresh_pct", "Move threshold %", "float", 0.35, 0.05, 3, 0.05),
    ]

    def entry(self, ctx, p):
        c = _closes(ctx.bars)
        k = p["lookback"]
        if len(c) <= k:
            return None, "warming up"
        ch = (c[-1] - c[-1 - k]) / c[-1 - k] * 100
        if ch >= p["thresh_pct"]:
            return Action.BUY_CE, f"+{ch:.2f}% burst"
        if ch <= -p["thresh_pct"]:
            return Action.BUY_PE, f"{ch:.2f}% burst"
        return None, "quiet"


class ThreeBarThrust(_BuyBase):
    KEY, NAME = "three_bar_thrust", "Three-Bar Thrust"
    PARAM_SCHEMA = _common()

    def entry(self, ctx, p):
        c = _closes(ctx.bars)
        if len(c) < 4:
            return None, "warming up"
        if c[-1] > c[-2] > c[-3] > c[-4]:
            return Action.BUY_CE, "3 rising closes"
        if c[-1] < c[-2] < c[-3] < c[-4]:
            return Action.BUY_PE, "3 falling closes"
        return None, "no thrust"


class SqueezeBreakout(_BuyBase):
    KEY, NAME = "squeeze_breakout", "Range Squeeze Breakout"
    PARAM_SCHEMA = _common() + [
        ParamSpec("channel", "Range bars", "int", 12, 4, 60),
        ParamSpec("squeeze_pct", "Max range % (squeeze)", "float", 0.5, 0.1, 3, 0.1),
    ]

    def entry(self, ctx, p):
        bars, n = ctx.bars, p["channel"]
        if len(bars) < n + 1:
            return None, "warming up"
        win = bars[-n - 1:-1]
        hi, lo = max(b.high for b in win), min(b.low for b in win)
        close = bars[-1].close
        rng = (hi - lo) / close * 100
        if rng > p["squeeze_pct"]:
            return None, "not compressed"
        if close > hi:
            return Action.BUY_CE, "squeeze breakout up"
        if close < lo:
            return Action.BUY_PE, "squeeze breakout down"
        return None, "coiling"


_STRATEGIES = [
    OpeningRangeBreakout, DonchianBreakout, EmaCrossover, EmaTrendPullback,
    SupertrendFollow, MacdCrossover, RsiMomentum, RsiReversion,
    BollingerBreakout, BollingerReversion, VwapTrend, VwapReversion,
    AtrBreakout, MomentumBurst, ThreeBarThrust, SqueezeBreakout,
]

for _cls in _STRATEGIES:
    register(_cls())
