from fastapi import APIRouter, Depends, HTTPException, status

from .. import strategies as strat_lib
from ..backtest_engine import run_backtest
from ..deps import get_current_user
from ..models import User
from ..optimizer import optimize
from ..schemas import (
    BacktestRequest,
    BacktestResult,
    OptimizeRequest,
    OptimizeResult,
)

router = APIRouter(prefix="/api", tags=["backtest"])


@router.post("/backtest", response_model=BacktestResult)
def backtest(payload: BacktestRequest, current_user: User = Depends(get_current_user)):
    try:
        strat_lib.get_strategy(payload.strategy_type)
    except KeyError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)
        )
    try:
        return run_backtest(payload)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )


@router.post("/optimize", response_model=OptimizeResult)
def optimize_strategy(
    payload: OptimizeRequest, current_user: User = Depends(get_current_user)
):
    try:
        strat_lib.get_strategy(payload.strategy_type)
    except KeyError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)
        )
    try:
        return optimize(payload)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )
