"""Dhan broker adapter (DhanHQ API v2).

Integration target: the official `dhanhq` Python SDK. Provides the options data
and execution surface the engine needs: instrument/security master, option chain
and expiry list, historical/intraday candles, a live tick WebSocket, orders /
positions / funds / margin, and the mandatory daily access-token refresh.

STATE: scaffolded. With no credentials, data methods transparently fall back to
the SyntheticOptionsProvider so the whole platform runs offline. Order placement
is gated and refuses unless live is explicitly enabled AND the SDK + credentials
are present — this adapter never trades on its own.

Wiring checklist when you connect Dhan (do NOT guess the token flow — read the
current DhanHQ docs):
  * pip install dhanhq
  * .env: DHAN_CLIENT_ID, DHAN_ACCESS_TOKEN (+ whatever the login flow needs)
  * download the instrument/security master daily; map
    (index, expiry, strike, CE/PE) -> Dhan security id (Nifty=NSE F&O/NFO,
    Sensex=BSE F&O/BFO)
  * confirm whether the Data API needs a separate subscription
  * implement the daily 08:45 token refresh per Dhan's documented method; on
    failure raise so the scheduler can fire a Telegram re-login alert
  * respect Dhan rate limits (request queue + throttle)
"""
from __future__ import annotations

from datetime import date, datetime

from .base import BrokerError, OrderRequest, OrderResult
from ..options.calendar import default_calendar
from ..options.instruments import OptionContract
from ..options.synthetic import SyntheticOptionsProvider


class DhanAdapter:
    provider = "dhan"
    mode = "live"
    supports_live = True

    def __init__(self, config: dict | None = None, secrets: dict | None = None,
                 live_enabled: bool = False):
        self.config = config or {}
        self.secrets = secrets or {}
        self.live_enabled = live_enabled
        self._client = None
        self._synthetic = SyntheticOptionsProvider()

    # ---- connection ----
    def _sdk(self):
        try:
            from dhanhq import dhanhq  # type: ignore

            return dhanhq
        except Exception:
            raise BrokerError(
                "Dhan SDK not installed. Run `pip install dhanhq` to enable the live "
                "adapter."
            )

    @property
    def connected(self) -> bool:
        return self._client is not None

    def connect(self) -> dict:
        client_id = self.secrets.get("client_id") or self.config.get("client_id")
        token = self.secrets.get("access_token")
        if not client_id or not token:
            raise BrokerError(
                "Dhan requires client_id (config) and access_token (secret)."
            )
        dhanhq = self._sdk()
        try:  # pragma: no cover - requires live creds
            self._client = dhanhq(client_id, token)
        except Exception as e:  # pragma: no cover
            raise BrokerError(f"Dhan connect failed: {e}")
        return {"status": "connected", "provider": "dhan"}

    def refresh_token_daily(self) -> dict:  # pragma: no cover - requires live creds
        """Daily (08:45) token refresh. Implement per current DhanHQ docs."""
        raise BrokerError(
            "Dhan daily token refresh is not implemented. Wire it to the DhanHQ "
            "login flow from their current docs; on failure the scheduler alerts "
            "via Telegram with a re-login button."
        )

    # ---- options data (synthetic fallback until connected) ----
    def expiries(self, index: str, count: int = 4) -> list[str]:
        return [d.isoformat() for d in default_calendar.weekly_expiries(index, count)]

    def spot(self, index: str, when: datetime | None = None) -> float:
        if self.connected:  # pragma: no cover
            # TODO: live LTP for the index via Dhan quote/feed.
            pass
        return self._synthetic.spot(index, when)

    def premium(self, contract: OptionContract, when: datetime | None = None) -> float:
        if self.connected:  # pragma: no cover
            # TODO: live premium via Dhan option chain / quote.
            pass
        return self._synthetic.premium(contract, when)

    def option_chain(self, index: str, expiry: date, when: datetime | None = None,
                     depth: int = 15) -> dict:
        if self.connected:  # pragma: no cover
            # TODO: live chain via Dhan option-chain API.
            pass
        return self._synthetic.option_chain(index, expiry, when, depth)

    def candles(self, index: str, interval_min: int, day: date) -> list[dict]:
        if self.connected:  # pragma: no cover
            # TODO: historical/intraday candles via Dhan.
            pass
        # Synthetic per-minute path aggregated to the requested interval.
        import numpy as np

        path = self._synthetic._day_path(index, day)
        out = []
        for i in range(0, len(path), interval_min):
            chunk = path[i:i + interval_min]
            if len(chunk) == 0:
                continue
            out.append({
                "t": i, "open": float(chunk[0]), "high": float(np.max(chunk)),
                "low": float(np.min(chunk)), "close": float(chunk[-1]), "volume": 0.0,
            })
        return out

    # ---- execution (gated) ----
    def _require_live(self):
        if not self.live_enabled:
            raise BrokerError(
                "Dhan live trading is not enabled. Orders route to paper until you "
                "enable live explicitly."
            )
        if not self.connected:
            self.connect()

    def margin_available(self) -> float | None:
        if not self.connected:
            return None
        try:  # pragma: no cover
            funds = self._client.get_fund_limits()
            return float(funds.get("availabelBalance", 0))  # per Dhan field name
        except Exception:
            return None

    def place_order(self, req: OrderRequest) -> OrderResult:  # pragma: no cover
        self._require_live()
        raise BrokerError(
            "Dhan place_order not wired: map the contract to a Dhan security id and "
            "call the SDK's place_order with a margin pre-check. See the wiring "
            "checklist in this module."
        )

    def cancel_order(self, broker_order_id: str) -> OrderResult:  # pragma: no cover
        self._require_live()
        raise BrokerError("Dhan cancel_order not implemented.")

    def positions(self) -> list[dict]:
        if not self.connected:
            return []
        try:  # pragma: no cover
            return self._client.get_positions() or []
        except Exception:
            return []
