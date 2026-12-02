"""Alice Blue broker adapter.

Integration target: the Alice Blue ANT API (official Postman collection +
Python SDK). Auth flow: API key from the ANT web app -> session/access token
(encrypted with the user id) -> REST order calls; a separate WebSocket feed
provides live market data.

SAFETY: scaffolded against the ANT API but gated exactly like the Kotak adapter.
It requires the SDK installed, the user's own credentials, and live trading
explicitly enabled; otherwise mutating calls raise BrokerError. No credentials
are shipped and no order is placed unless the caller opted in.

Expected config (non-secret):  {user_id}
Expected secrets:              {api_key}
"""
from __future__ import annotations

from .base import BrokerClient, BrokerError, OrderRequest, OrderResult


class AliceBlueBroker(BrokerClient):
    provider = "alice_blue"
    mode = "live"
    supports_live = True

    def __init__(self, config: dict, secrets: dict, live_enabled: bool):
        self.config = config or {}
        self.secrets = secrets or {}
        self.live_enabled = live_enabled
        self._client = None

    def _require_live(self):
        if not self.live_enabled:
            raise BrokerError(
                "Live trading is not enabled for this Alice Blue account. Enable it "
                "explicitly after verifying order formats with the ANT Postman collection."
            )

    def _sdk(self):
        try:
            from pya3 import Aliceblue  # type: ignore

            return Aliceblue
        except Exception:
            raise BrokerError(
                "Alice Blue SDK not installed. Run `pip install pya3` to enable this "
                "adapter (or wire the official ANT REST calls directly)."
            )

    def connect(self) -> dict:
        Aliceblue = self._sdk()
        if not self.config.get("user_id") or not self.secrets.get("api_key"):
            raise BrokerError("Alice Blue requires user_id (config) and api_key (secret).")
        try:  # pragma: no cover - requires live creds
            self._client = Aliceblue(
                user_id=self.config["user_id"], api_key=self.secrets["api_key"]
            )
            self._client.get_session_id()
        except Exception as e:  # pragma: no cover
            raise BrokerError(f"Alice Blue connect failed: {e}")
        return {"status": "connected"}

    def quote(self, symbol: str) -> dict:
        from .. import market_data

        return market_data.get_last_price(symbol)

    def place_order(self, req: OrderRequest) -> OrderResult:
        self._require_live()
        if self._client is None:
            self.connect()
        # The ANT SDK expects an Instrument object + enums; build them here from
        # req.symbol before calling self._client.place_order(...).
        raise BrokerError(
            "Alice Blue place_order not wired: build the Instrument + order enums from "
            "the symbol and call the ANT SDK. See README 'Connecting a real brokerage'."
        )

    def cancel_order(self, broker_order_id: str) -> OrderResult:
        self._require_live()
        raise BrokerError("Alice Blue cancel not implemented; wire SDK cancel_order().")

    def order_status(self, broker_order_id: str) -> OrderResult:
        raise BrokerError("Alice Blue order_status not implemented; wire SDK order_data().")

    def positions(self) -> list[dict]:
        return []
