from fastapi import APIRouter, Depends

from ..config import get_settings
from ..deps import get_current_user
from ..models import User
from ..services import scheduler as sched

router = APIRouter(prefix="/api/scheduler", tags=["scheduler"])


@router.get("/status")
def status(current_user: User = Depends(get_current_user)):
    settings = get_settings()
    return {
        "enabled": settings.scheduler_enabled,
        "interval_seconds": settings.scheduler_interval_seconds,
        "square_off_time": settings.square_off_time,
        "note": (
            "When enabled, live strategies are evaluated automatically on this "
            "interval and routed through the OMS (paper unless live trading is "
            "explicitly enabled). Set SCHEDULER_ENABLED=true to turn it on."
        ),
    }


@router.post("/run-now")
def run_now(current_user: User = Depends(get_current_user)):
    """Run one automation pass for the current user: enforce stop-loss /
    take-profit exit levels on open positions, then act on strategy signals."""
    return sched.tick(owner_id=current_user.id)
