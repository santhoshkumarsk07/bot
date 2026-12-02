"""Strategy parameter optimization ("training").

Algo strategies are not trained like neural nets — they are *tuned*. This module
grid-searches a strategy's parameters over real historical data, scores each
combination with a backtest, and returns the best-performing parameter sets.

To reduce overfitting risk it splits the data chronologically into an in-sample
("train") window and an out-of-sample ("test") window: the train window is the
earlier bars, the test window the later, unseen bars. Parameters are ranked on
the train window and re-scored on the test window so you can see whether the edge
holds out of sample. Data is fetched once and reused across all combinations.
"""
from __future__ import annotations

import itertools

from . import market_data, strategies
from .backtest_engine import simulate, slice_data
from .schemas import OptimizeRequest, OptimizeResult, OptimizeTrial

MAX_COMBINATIONS = 300


def _grid(strategy_type: str) -> dict[str, list]:
    sdef = strategies.get_strategy(strategy_type)
    return {p.key: (p.optimize or [p.default]) for p in sdef.params}


def _valid(combo: dict) -> bool:
    if "fast_period" in combo and "slow_period" in combo:
        if combo["fast_period"] >= combo["slow_period"]:
            return False
    if "entry_period" in combo and "exit_period" in combo:
        if combo["exit_period"] >= combo["entry_period"]:
            return False
    return True


def _score(result, metric: str) -> float:
    return {
        "total_return": result.total_return_pct,
        "sharpe": result.sharpe_ratio,
        "profit_factor": result.profit_factor,
    }.get(metric, result.total_return_pct)


def optimize(req: OptimizeRequest) -> OptimizeResult:
    grid = _grid(req.strategy_type)
    keys = list(grid.keys())
    combos = [dict(zip(keys, v)) for v in itertools.product(*grid.values())]
    combos = [c for c in combos if _valid(c)]
    if len(combos) > MAX_COMBINATIONS:
        combos = combos[:MAX_COMBINATIONS]

    # Fetch once, reuse for every combination.
    data = market_data.get_price_data(req.symbol, req.days)
    n = len(data.close)

    if req.use_split and n >= 60:
        split_idx = max(int(n * req.train_fraction), 30)
        split_idx = min(split_idx, n - 20)  # keep a non-trivial test window
        train_data = slice_data(data, 0, split_idx)
        test_data = slice_data(data, split_idx, n)
    else:
        train_data = data
        test_data = None

    sim_kwargs = dict(
        quantity=req.quantity, capital=req.capital,
        stop_loss_pct=req.stop_loss_pct, take_profit_pct=req.take_profit_pct,
        commission_pct=req.commission_pct, slippage_pct=req.slippage_pct,
    )

    trials: list[OptimizeTrial] = []
    for combo in combos:
        params = strategies.resolve_params(req.strategy_type, combo)
        train = simulate(train_data, req.strategy_type, params, **sim_kwargs)
        trial = OptimizeTrial(
            params=combo,
            train_return_pct=train.total_return_pct,
            train_sharpe=train.sharpe_ratio,
            train_trades=train.total_trades,
            train_win_rate=train.win_rate,
            train_max_drawdown_pct=train.max_drawdown_pct,
            score=_score(train, req.metric),
        )
        if test_data is not None:
            test = simulate(test_data, req.strategy_type, params, **sim_kwargs)
            trial.test_return_pct = test.total_return_pct
            trial.test_sharpe = test.sharpe_ratio
            trial.test_win_rate = test.win_rate
        trials.append(trial)

    trials.sort(key=lambda t: t.score, reverse=True)
    top = trials[: req.top_n]

    return OptimizeResult(
        symbol=data.symbol, resolved_symbol=data.resolved, data_source=data.source,
        strategy_type=req.strategy_type, metric=req.metric, use_split=req.use_split,
        combinations_tested=len(combos), trials=top,
        best_params=top[0].params if top else {},
    )
