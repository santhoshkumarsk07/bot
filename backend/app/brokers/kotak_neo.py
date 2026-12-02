"""Kotak Neo broker adapter.

Integration target: the official `neo_api_client` SDK (PyPI: `kotakneoapi`).
Auth flow: consumer access token -> TOTP registration -> MPIN validation ->
session (trading token + SID), then order calls to the session base URL.

SAFETY: this adapter is scaffolded against the SDK but requires (a) the SDK
installed, (b) the user's own credentials, and (c) live trading explicitly
enabled. Until then every mutating call raises BrokerError. It never ships
credentials and never places an order unless the caller has opted in. Review and
test against Kotak's sandbox before trading real money.

Expected config (non-secret):  {mobile, ucc, environment: "prod"|"uat"}
Expected secrets:              {consumer_key, consumer_secret, access_token,
                                neo_fin_key, mpin}
"""
from __future__ import annotations

from .base import BrokerClient, BrokerError, OrderRequest, OrderResult


class KotakNeoBroker(BrokerClient):
    provider = "kotak_neo"
    mode = "live"
    supports_live = True

    def __init__(self, config: dict, secrets: dict, live_enabled: bool):
        self.config = config or {}
        self.secrets = secrets or {}
        self.live_enabled = live_enabled
        self._client = None  # lazy neo_api_client.NeoAPI

    def _require_live(self):
        if not self.live_enabled:
            raise BrokerError(
                "Live trading is not enabled for this Kotak Neo account. Enable it "
                "explicitly after testing in Kotak's sandbox."
            )

    def _sdk(self):
        try:
            from neo_api_client import NeoAPI  # type: ignore
        except Exception:
            raise BrokerError(
                "Kotak Neo SDK not installed. Run `pip install kotakneoapi` to enable "
                "this adapter."
            )
        return NeoAPI

    def connect(self) -> dict:
        NeoAPI = self._sdk()
        required = ["consumer_key", "consumer_secret", "access_token"]
        missing = [k for k in required if not self.secrets.get(k)]
        if missing:
            raise BrokerError(f"Missing Kotak Neo credentials: {', '.join(missing)}")
        try:
            self._client = NeoAPI(
                consumer_key=self.secrets["consumer_key"],
                consumer_secret=self.secrets["consumer_secret"],
                environment=self.config.get("environment", "prod"),
                access_token=self.secrets["access_token"],
            )
            # The real flow then calls totp_login / totp_validate with mobile + mpin.
            # Left to the integrator with their live credentials.
        except Exception as e:  # pragma: no cover - depends on live SDK
            raise BrokerError(f"Kotak Neo connect failed: {e}")
        return {"status": "session_initialized", "note": "complete TOTP/MPIN to trade"}

    def quote(self, symbol: str) -> dict:
        # The SDK's quotes call needs instrument tokens; wire it here. Until then
        # fall back to the shared market-data source so the app still shows prices.
        from .. import market_data

        return market_data.get_last_price(symbol)

    def place_order(self, req: OrderRequest) -> OrderResult:
        self._require_live()
        if self._client is None:
            self.connect()
        try:  # pragma: no cover - requires live session
            resp = self._client.place_order(
                exchange_segment=self.config.get("exchange_segment", "nse_cm"),
                product=req.product,
                order_type="MKT" if req.order_type.upper() == "MARKET" else "L",
                quantity=str(req.quantity),
                trading_symbol=req.symbol,
                transaction_type="B" if req.side.upper() == "BUY" else "S",
                price="0" if req.order_type.upper() == "MARKET"
                else str(req.limit_price),
            )
            return OrderResult(
                broker_order_id=str(resp.get("nOrdNo") or resp.get("orderId") or ""),
                status="SUBMITTED",
                message="Submitted to Kotak Neo.",
                raw=resp,
            )
        except BrokerError:
            raise
        except Exception as e:
            raise BrokerError(f"Kotak Neo order failed: {e}")

    def cancel_order(self, broker_order_id: str) -> OrderResult:
        self._require_live()
        raise BrokerError("Kotak Neo cancel not implemented; wire SDK cancel_order().")

    def order_status(self, broker_order_id: str) -> OrderResult:
        raise BrokerError("Kotak Neo order_status not implemented; wire SDK order_report().")

    def positions(self) -> list[dict]:
        if self._client is None:
            return []
        try:  # pragma: no cover
            return self._client.positions().get("data", [])
        except Exception:
            return []
