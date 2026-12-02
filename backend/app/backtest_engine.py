"""Strategy-agnostic backtester.

Runs any strategy from `strategies.REGISTRY` over real market data (via
`market_data`) and converts its target-position signals into trades, applying
stop-loss, take-profit, and per-trade commission. Long/flat only.

The core simulation (`simulate`) operates on a `PriceData` object, so callers
(the optimizer) can fetch once and backtest on chronological slices for true
in-sample / out-of-sample evaluation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import market_data, strategies
from .schemas import BacktestRequest, BacktestResult, BacktestTrade


def _build_df(data: market_data.PriceData) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open": data.open,
            "high": data.high,
            "low": data.low,
            "close": data.close,
            "volume": data.volume,
        },
        index=pd.to_datetime(data.dates),
    )


def slice_data(data: market_data.PriceData, start: int, end: int | None = None) -> market_data.PriceData:
    end = len(data.close) if end is None else end
    return market_data.PriceData(
        symbol=data.symbol, resolved=data.resolved, source=data.source,
        dates=data.dates[start:end],
        close=data.close[start:end], high=data.high[start:end],
        low=data.low[start:end], open=data.open[start:end],
        volume=data.volume[start:end],
    )


def simulate(
    data: market_data.PriceData,
    strategy_type: str,
    params: dict,
    *,
    quantity: int,
    capital: float,
    stop_loss_pct: float,
    take_profit_pct: float,
    commission_pct: float,
    slippage_pct: float = 0.0,
) -> BacktestResult:
    """Realistic long/flat simulation.

    - No look-ahead: a signal computed from bar i's close is acted on at bar
      i+1's OPEN (we hold `target[i-1]` into bar i).
    - Intrabar risk: stop-loss / take-profit are checked against each bar's
      LOW / HIGH, not just the close, with gap handling at the open.
    - Costs: commission (per side, % of notional) and slippage (% of price,
      adverse on both entry and exit).
    """
    df = _build_df(data)
    close = df["close"].to_numpy(dtype=float)
    high = df["high"].to_numpy(dtype=float)
    low = df["low"].to_numpy(dtype=float)
    open_ = df["open"].to_numpy(dtype=float)
    dates = data.dates
    n = len(close)

    target = np.asarray(
        strategies.generate_signals(strategy_type, df, params), dtype=int
    )

    commission_rate = commission_pct / 100.0
    slip = slippage_pct / 100.0
    qty = quantity
    cash = capital
    equity_curve: list[float] = []
    trades: list[BacktestTrade] = []

    in_position = False
    entry_price = 0.0
    entry_index = 0

    def buy_fill(p: float) -> float:
        return p * (1 + slip)

    def sell_fill(p: float) -> float:
        return p * (1 - slip)

    def close_trade(exit_price: float, i: int, reason: str):
        nonlocal cash, in_position
        gross = qty * (exit_price - entry_price)
        commission = commission_rate * qty * (entry_price + exit_price)
        pnl = round(gross - commission, 2)
        cash += pnl
        trades.append(
            BacktestTrade(
                entry_index=entry_index, exit_index=i,
                entry_date=dates[entry_index], exit_date=dates[i],
                entry_price=round(entry_price, 2), exit_price=round(exit_price, 2),
                side="LONG", pnl=pnl, reason=reason,
            )
        )
        in_position = False

    for i in range(n):
        o, h, l, c = float(open_[i]), float(high[i]), float(low[i]), float(close[i])

        # 1) Act on the previous bar's signal at THIS bar's open.
        prev_signal = target[i - 1] if i > 0 else 0
        if not in_position and prev_signal == 1:
            in_position = True
            entry_price = buy_fill(o)
            entry_index = i
        elif in_position and prev_signal == 0:
            close_trade(sell_fill(o), i, "signal_exit")

        # 2) Intrabar stop-loss / take-profit on this bar's range.
        if in_position:
            stop_price = entry_price * (1 - stop_loss_pct / 100.0) if stop_loss_pct > 0 else None
            tp_price = entry_price * (1 + take_profit_pct / 100.0) if take_profit_pct > 0 else None
            # Conservative: if both could trigger in one bar, assume stop first.
            if stop_price is not None and l <= stop_price:
                fill = min(o, stop_price)  # gap-down fills at the open
                close_trade(sell_fill(fill), i, "stop_loss")
            elif tp_price is not None and h >= tp_price:
                fill = max(o, tp_price)    # gap-up fills at the open
                close_trade(sell_fill(fill), i, "take_profit")

        # 3) Mark-to-market equity at the close.
        if in_position:
            equity_curve.append(round(cash + qty * (c - entry_price), 2))
        else:
            equity_curve.append(round(cash, 2))

    if in_position:
        close_trade(sell_fill(float(close[-1])), n - 1, "end_of_data")
        equity_curve[-1] = round(cash, 2)

    return _summarize(
        data, strategy_type, params, capital, close, equity_curve, trades
    )


def run_backtest(req: BacktestRequest) -> BacktestResult:
    params = strategies.resolve_params(req.strategy_type, req.params)
    data = market_data.get_price_data(req.symbol, req.days)
    return simulate(
        data, req.strategy_type, params,
        quantity=req.quantity, capital=req.capital,
        stop_loss_pct=req.stop_loss_pct, take_profit_pct=req.take_profit_pct,
        commission_pct=req.commission_pct, slippage_pct=req.slippage_pct,
    )


def _summarize(data, strategy_type, params, capital, prices, equity_curve, trades) -> BacktestResult:
    wins = sum(1 for t in trades if t.pnl > 0)
    losses = sum(1 for t in trades if t.pnl <= 0)
    total = len(trades)
    win_rate = round((wins / total) * 100.0, 2) if total else 0.0

    curve = np.array(equity_curve, dtype=float)
    running_max = np.maximum.accumulate(curve) if len(curve) else curve
    drawdowns = (curve - running_max) / running_max * 100.0 if len(curve) else curve
    max_dd = round(float(drawdowns.min()), 2) if len(drawdowns) else 0.0

    if len(curve) > 2:
        rets = np.diff(curve) / curve[:-1]
        std = rets.std()
        sharpe = round(float(rets.mean() / std * np.sqrt(252)), 2) if std > 0 else 0.0
    else:
        sharpe = 0.0

    buy_hold = round((float(prices[-1]) - float(prices[0])) / float(prices[0]) * 100.0, 2) if len(prices) else 0.0
    ending = round(float(curve[-1]) if len(curve) else capital, 2)
    total_return = round((ending - capital) / capital * 100.0, 2)

    ohlc = [
        {
            "date": data.dates[i],
            "o": float(data.open[i]),
            "h": float(data.high[i]),
            "l": float(data.low[i]),
            "c": float(data.close[i]),
            "v": float(data.volume[i]) if i < len(data.volume) else 0.0,
        }
        for i in range(len(data.close))
    ]

    gross_profit = sum(t.pnl for t in trades if t.pnl > 0)
    gross_loss = abs(sum(t.pnl for t in trades if t.pnl < 0))
    if gross_loss > 0:
        profit_factor = round(gross_profit / gross_loss, 2)
    else:
        profit_factor = 999.0 if gross_profit > 0 else 0.0

    return BacktestResult(
        symbol=data.symbol, resolved_symbol=data.resolved, data_source=data.source,
        strategy_type=strategy_type, params=params,
        starting_capital=round(capital, 2), ending_capital=ending,
        total_return_pct=total_return, buy_hold_return_pct=buy_hold,
        total_trades=total, wins=wins, losses=losses, win_rate=win_rate,
        max_drawdown_pct=max_dd, sharpe_ratio=sharpe, profit_factor=profit_factor,
        trades=trades, equity_curve=equity_curve,
        price_series=[float(p) for p in prices], dates=data.dates,
        ohlc=ohlc,
    )
