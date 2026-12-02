import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .database import Base, engine
from .services import scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
from .routers import (
    audit,
    auth,
    backtest,
    broker_accounts,
    dashboard,
    market,
    options,
    orders,
    org,
    paper,
    risk,
    scheduler as scheduler_router,
    strategies,
    ws,
)

settings = get_settings()

Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Overlay any saved Settings edits (custom/removed holidays, expiry days) onto
    # the live trading calendar before the scheduler starts.
    try:
        from .database import SessionLocal
        from .options.settings_store import apply_to_calendar
        with SessionLocal() as db:
            apply_to_calendar(db)
    except Exception:
        logging.getLogger("algodesk").warning("calendar overlay skipped", exc_info=True)
    scheduler.start_scheduler()
    from .options import scheduler as options_scheduler
    options_scheduler.start()
    yield
    scheduler.shutdown_scheduler()
    options_scheduler.shutdown()


app = FastAPI(title=settings.app_name, version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(strategies.router)
app.include_router(dashboard.router)
app.include_router(backtest.router)
app.include_router(market.router)
app.include_router(paper.router)
app.include_router(broker_accounts.router)
app.include_router(orders.router)
app.include_router(risk.router)
app.include_router(audit.router)
app.include_router(scheduler_router.router)
app.include_router(org.router)
app.include_router(ws.router)
app.include_router(options.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}
