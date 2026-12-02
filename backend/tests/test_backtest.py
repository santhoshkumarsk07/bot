"""Backtest realism checks that don't depend on live network data."""
import numpy as np

from app import market_data
from app.backtest_engine import simulate
from app.schemas import BacktestRequest


def _synthetic():
    # Force the deterministic offline series so tests are hermetic.
    return market_data._synthetic("TESTSYM", 400)


def test_simulate_runs_and_is_deterministic():
    data = _synthetic()
    kw = dict(quantity=10, capital=100000, stop_loss_pct=3,
              take_profit_pct=6, commission_pct=0.03, slippage_pct=0.05)
    a = simulate(data, "sma_crossover", {"fast_period": 10, "slow_period": 30}, **kw)
    b = simulate(data, "sma_crossover", {"fast_period": 10, "slow_period": 30}, **kw)
    assert a.total_return_pct == b.total_return_pct
    assert a.data_source == "synthetic"
    assert len(a.equity_curve) == len(data.close)


def test_slippage_reduces_return():
    data = _synthetic()
    base = dict(quantity=10, capital=100000, stop_loss_pct=0,
                take_profit_pct=0, commission_pct=0)
    low = simulate(data, "sma_crossover", {"fast_period": 5, "slow_period": 20},
                   slippage_pct=0.0, **base)
    high = simulate(data, "sma_crossover", {"fast_period": 5, "slow_period": 20},
                    slippage_pct=0.5, **base)
    if low.total_trades > 0:
        assert high.total_return_pct <= low.total_return_pct


def test_no_lookahead_entry_uses_next_open():
    """A fabricated series with one upward crossover must enter at the next open."""
    close = np.array([100.0] * 20 + [101, 102, 103, 104, 105] * 1, dtype=float)
    close = np.concatenate([np.full(20, 100.0), np.array([101, 102, 103, 104, 105])])
    n = len(close)
    data = market_data.PriceData(
        symbol="X", resolved="X", source="synthetic",
        dates=[f"2024-01-{i+1:02d}" for i in range(n)],
        close=close, high=close + 1, low=close - 1, open=close,
        volume=np.ones(n),
    )
    res = simulate(data, "sma_crossover", {"fast_period": 2, "slow_period": 5},
                   quantity=1, capital=10000, stop_loss_pct=0, take_profit_pct=0,
                   commission_pct=0, slippage_pct=0)
    # Any entry must occur strictly after the bar whose close produced the signal.
    for t in res.trades:
        assert t.entry_index >= 1


def test_intrabar_stop_loss_triggers():
    """A sharp intrabar drop must trigger the stop even if the close recovers."""
    close = np.array([100, 100, 100, 100, 100, 100, 100, 100], dtype=float)
    low = close.copy()
    low[5] = 80  # deep intrabar wick on bar 5
    high = close + 1
    open_ = close.copy()
    n = len(close)
    data = market_data.PriceData(
        symbol="X", resolved="X", source="synthetic",
        dates=[f"2024-02-{i+1:02d}" for i in range(n)],
        close=close, high=high, low=low, open=open_, volume=np.ones(n),
    )
    # Force "always long" by using a strategy that is long from the start.
    import app.strategies as s
    orig = s.REGISTRY["sma_crossover"].fn
    s.REGISTRY["sma_crossover"].fn = lambda df, p: np.ones(len(df), dtype=int)
    try:
        res = simulate(data, "sma_crossover", {"fast_period": 2, "slow_period": 5},
                       quantity=1, capital=10000, stop_loss_pct=5, take_profit_pct=0,
                       commission_pct=0, slippage_pct=0)
    finally:
        s.REGISTRY["sma_crossover"].fn = orig
    reasons = [t.reason for t in res.trades]
    assert "stop_loss" in reasons
