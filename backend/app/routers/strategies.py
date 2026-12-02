from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import strategies as strat_lib
from ..database import get_db
from ..deps import get_current_user, require_role
from ..models import Strategy, User
from ..schemas import StrategyCreate, StrategyOut, StrategyUpdate

router = APIRouter(prefix="/api/strategies", tags=["strategies"])

VALID_STATUS = {"live", "paper", "stopped"}


def _validate(payload: StrategyCreate | StrategyUpdate) -> dict:
    if payload.status not in VALID_STATUS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"status must be one of {sorted(VALID_STATUS)}.",
        )
    try:
        resolved = strat_lib.resolve_params(payload.strategy_type, payload.params)
    except KeyError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)
        )
    # Guard obvious invalid combinations.
    if "fast_period" in resolved and "slow_period" in resolved:
        if resolved["fast_period"] >= resolved["slow_period"]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="fast period must be smaller than slow period.",
            )
    return resolved


@router.get("/catalog")
def catalog(current_user: User = Depends(get_current_user)):
    """The strategy library: available strategies and their parameter schemas."""
    return strat_lib.list_strategies()


@router.get("", response_model=list[StrategyOut])
def list_strategies(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    rows = (
        db.query(Strategy)
        .filter(Strategy.owner_id == current_user.id)
        .order_by(Strategy.created_at.desc())
        .all()
    )
    return [StrategyOut.model_validate(r) for r in rows]


@router.post("", response_model=StrategyOut, status_code=status.HTTP_201_CREATED)
def create_strategy(
    payload: StrategyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    resolved = _validate(payload)
    data = payload.model_dump()
    data["params"] = resolved
    strategy = Strategy(owner_id=current_user.id, **data)
    db.add(strategy)
    db.commit()
    db.refresh(strategy)
    return StrategyOut.model_validate(strategy)


def _get_owned(db: Session, user: User, strategy_id: int) -> Strategy:
    strategy = db.get(Strategy, strategy_id)
    if strategy is None or strategy.owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found."
        )
    return strategy


@router.get("/{strategy_id}", response_model=StrategyOut)
def get_strategy(
    strategy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return StrategyOut.model_validate(_get_owned(db, current_user, strategy_id))


@router.put("/{strategy_id}", response_model=StrategyOut)
def update_strategy(
    strategy_id: int,
    payload: StrategyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    resolved = _validate(payload)
    strategy = _get_owned(db, current_user, strategy_id)
    data = payload.model_dump()
    data["params"] = resolved
    for key, value in data.items():
        setattr(strategy, key, value)
    db.commit()
    db.refresh(strategy)
    return StrategyOut.model_validate(strategy)


@router.delete("/{strategy_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_strategy(
    strategy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("trader", "admin")),
):
    strategy = _get_owned(db, current_user, strategy_id)
    db.delete(strategy)
    db.commit()
