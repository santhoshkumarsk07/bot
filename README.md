# AlgoDesk

An organizational-grade algorithmic-trading platform: accounts, a P&L dashboard,
a strategy library, a realistic backtester + optimizer on **real market data**,
an order-management system with a **risk engine and audit trail**, a pluggable
**brokerage layer** (paper by default; Kotak Neo / Alice Blue adapters), and an
automated strategy scheduler. React (Vite) frontend, FastAPI backend.

> **Branding is a placeholder.** "AlgoDesk" + the blue light theme are stand-ins.
>
> **Not investment advice. Trade at your own risk.** Strategies are standard,
> publicly documented techniques provided as reference implementations.
> Backtests are historical simulations; paper trading is simulated. Live order
> placement is OFF by default and gated behind multiple explicit switches.

---

## Architecture

Dependencies flow inward; the OMS is the single path every order takes.

```
            ┌─────────────── FastAPI routers ───────────────┐
 auth  strategies  backtest  optimize  market  paper  orders  brokers  risk  audit  scheduler
            └───────────────────────┬───────────────────────┘
                                    │
            services/   oms ──► risk (pre-trade checks) ──► brokers/* ──► audit
                         │
 market_data (yfinance + offline fallback)   strategies (indicator library)
 backtest_engine (realistic sim)   optimizer (grid search + train/test)
                                    │
                           SQLAlchemy models (SQLite / Postgres)
```

| Concern | File |
| --- | --- |
| Real market data + aliases + offline fallback | `app/market_data.py` |
| Strategy library (indicators, signals, registry) | `app/strategies.py` |
| Realistic backtest engine | `app/backtest_engine.py` |
| Parameter optimizer + train/test split | `app/optimizer.py` |
| **Order Management System** | `app/services/oms.py` |
| **Risk engine** (pre-trade checks) | `app/services/risk.py` |
| **Audit log** | `app/services/audit.py` |
| **Strategy scheduler** (auto-run + square-off) | `app/services/scheduler.py` |
| **Broker adapters** (paper / Kotak Neo / Alice Blue) | `app/brokers/` |
| Encrypted credential vault | `app/crypto.py` |

## Features

- **Auth** — email/password, JWT, protected routes.
- **Real market data** — free, no key, via Yahoo Finance (`yfinance`). NSE/BSE
  (`NIFTY`→^NSEI, `RELIANCE.NS`), US (`AAPL`), crypto (`BTC-USD`). Labelled
  synthetic fallback when offline.
- **Strategy library** — SMA / EMA crossover, RSI reversion, MACD, Bollinger
  reversion, Donchian breakout; each parameterised with a schema the UI renders.
- **Realistic backtester** — **no look-ahead** (fills at the next bar's open),
  **intrabar** stop-loss / take-profit on the bar high/low with gap handling,
  **slippage + commission**, and metrics vs buy & hold (Sharpe, win rate, max
  drawdown, profit factor).
- **Optimizer** — grid search over real history with a true **out-of-sample
  train/test split** to expose overfitting.
- **Order Management System** — every order (manual, strategy, or scheduled)
  flows through one path: idempotency → persist → **risk pre-check** → broker →
  lifecycle update (PENDING/SUBMITTED/FILLED/PARTIAL/REJECTED/CANCELLED) → trade
  creation → **audit**.
- **Risk engine** — kill switch, max open positions, max order value, max daily
  loss, max per-symbol exposure. Configurable per user; blocks are audited.
- **Brokerage layer** — abstract `BrokerClient`; **PaperBroker** works out of the
  box (fills at the latest real price); **Kotak Neo** and **Alice Blue** adapters
  are scaffolded against their official SDKs and gated (see below).
- **Scheduler + automatic exits** — opt-in background runner. Each pass first
  enforces every open position's **stop-loss / take-profit level** against the
  latest real price (auto-closing through the OMS), then acts on strategy signal
  flips, and squares off intraday positions at a set time. So a live position
  exits on its levels, not only when the signal changes.
- **Auth hardening** — short-lived access tokens + refresh tokens
  (`POST /api/auth/refresh`), password strength policy, per-IP rate limiting on
  auth endpoints, and account lockout after repeated failed logins.
- **Organizations + roles (RBAC)** — each signup creates an organization and an
  admin. Admins add members and assign roles: **admin** (manage members, roles,
  risk limits, brokers, trade), **trader** (place/cancel orders, run & edit
  strategies, kill switch), **viewer** (read-only). Enforced on every mutating
  endpoint.
- **Live quote feed** — a WebSocket push feed (`/api/ws/quotes`) streams prices
  to the top-bar ticker, replacing polling (broker tick feeds plug in here).
- **Database migrations** — Alembic migrations under `backend/alembic/`
  (`alembic upgrade head`); SQLite for dev, Postgres for production.
- **Audit trail** — every order, auto-exit, risk block, broker, org and auth event.

## Safety model for live trading (read before connecting real money)

Live order placement requires **all** of the following, so it can never happen by
accident:

1. `ALLOW_LIVE_TRADING=true` — the server-wide master switch (default **false**).
2. A connected broker account with **live enabled** on that account.
3. The broker's **SDK installed** and the adapter's order calls implemented.
4. Valid credentials (stored **encrypted**, never returned by the API).

With any of these missing, the system runs in **paper** mode. The kill switch and
risk limits apply to live and paper orders alike.

## Connecting a real brokerage account

The app talks to an abstract `BrokerClient` (`app/brokers/`). Adapters:

- **`PaperBroker`** — default; simulated fills, no credentials, no risk.
- **`KotakNeoBroker`** — scaffolded against the official `neo_api_client` SDK
  (`pip install kotakneoapi`). Auth: consumer access token → TOTP → MPIN →
  session; order endpoint `/quick/order/rule/ms/place`.
- **`AliceBlueBroker`** — scaffolded against the Alice Blue **ANT API** (official
  Postman collection + `pya3`). Auth: API key from the ANT web app → session id.

To go live with a broker:

1. `pip install` its SDK.
2. Finish the adapter's `connect` / `place_order` / `cancel_order` /
   `order_status` using your credentials (read from the encrypted store).
3. Connect the account on the **Brokers** page (secrets are encrypted at rest),
   enable live on it, and set `ALLOW_LIVE_TRADING=true`.
4. Test against the broker's sandbox, start on paper, then enable live
   deliberately. Add your own guardrails. **Real orders move real money.**

## Run locally

Backend:
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows; source .venv/bin/activate otherwise
pip install -r requirements.txt
copy .env.example .env            # set a real SECRET_KEY
python -m app.seed                # demo account + sample strategies
python -m uvicorn app.main:app --reload --port 8000
```
Frontend:
```bash
cd frontend
npm install
npm run dev
```
App: http://localhost:5173 · API docs: http://localhost:8000/docs
**Demo login:** `demo@algodesk.app` / `demo1234`

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```
Covers auth, backtest realism (no look-ahead, intrabar stop, slippage), the risk
engine, the OMS, and credential safety.

## Deploy (Docker)

```bash
# set POSTGRES_PASSWORD, SECRET_KEY, FERNET_KEY in a .env beside docker-compose.yml
docker compose up --build
```
Brings up Postgres + API (:8000) + nginx-served web (:8080, proxies /api).

## Key API endpoints

```
auth:       POST /api/auth/signup | /login     GET /api/auth/me
strategies: GET /api/strategies/catalog        CRUD /api/strategies
backtest:   POST /api/backtest                 POST /api/optimize
market:     GET /api/market/quote?symbol=      GET /api/market/symbols
orders:     GET/POST /api/orders               POST /api/orders/{id}/cancel
brokers:    GET /api/brokers/providers         CRUD /api/brokers/accounts
                                               POST /api/brokers/accounts/{id}/test | /live
risk:       GET/PUT /api/risk                   POST /api/risk/kill-switch
audit:      GET /api/audit
scheduler:  GET /api/scheduler/status           POST /api/scheduler/run-now
paper:      GET /api/paper/broker | /positions  POST /api/paper/order | /close/{id} | /run-strategy/{id}
dashboard:  GET /api/dashboard/summary
```

## Migrations

Dev uses `create_all` for convenience. For production, use Alembic:

```bash
cd backend
alembic upgrade head          # build / migrate the schema
alembic revision --autogenerate -m "describe change"   # after model changes
```

## Roadmap (not yet built)

- True intraday broker tick feed wired into the WebSocket stream (today it
  pushes polled quotes).
- Org-wide shared data (strategies/positions visible across the org; today data
  is per-user with org-level roles).
- Shorting, options / multi-leg, portfolio-level position sizing.
- Partial-fill polling and order-modify for live brokers.
