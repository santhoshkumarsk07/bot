"""Paper broker: simulated fills at the latest real market price.

Fully working, no credentials, no risk. Market orders fill immediately at the
latest price (from `market_data`); limit orders fill if the limit is marketable
versus the current price, otherwise they stay SUBMITTED (the scheduler/OMS can
re-check them). Used as the default and for dry-runs of live strategies.
"""
from __future__ import annotations

from .. import market_data
from .base import BrokerClient, BrokerError, OrderRequest, OrderResult


class PaperBroker(BrokerClient):
    provider = "paper"
    mode = "paper"
    supports_live = False

    def connect(self) -> dict:
        return {"status": "connected", "mode": "paper"}

    def quote(self, symbol: str) -> dict:
        return market_data.get_last_price(symbol)

    def place_order(self, req: OrderRequest) -> OrderResult:
        if req.quantity <= 0:
            raise BrokerError("quantity must be positive")
        if req.side.upper() not in ("BUY", "SELL"):
            raise BrokerError("side must be BUY or SELL")

        price = self.quote(req.symbol)["price"]

        if req.order_type.upper() == "LIMIT":
            if req.limit_price is None:
                raise BrokerError("limit_price required for LIMIT orders")
            marketable = (
                (req.side.upper() == "BUY" and price <= req.limit_price)
                or (req.side.upper() == "SELL" and price >= req.limit_price)
            )
            if not marketable:
                return OrderResult(
                    broker_order_id=f"paper-{req.client_order_id}",
                    status="SUBMITTED",
                    filled_quantity=0,
                    average_price=None,
                    message="Limit not marketable; resting.",
                )
            price = req.limit_price

        return OrderResult(
            broker_order_id=f"paper-{req.client_order_id}",
            status="FILLED",
            filled_quantity=req.quantity,
            average_price=round(float(price), 2),
            message="Paper fill at last price.",
        )

    def cancel_order(self, broker_order_id: str) -> OrderResult:
        return OrderResult(
            broker_order_id=broker_order_id, status="CANCELLED",
            message="Paper order cancelled.",
        )

    def order_status(self, broker_order_id: str) -> OrderResult:
        return OrderResult(broker_order_id=broker_order_id, status="FILLED")

    def positions(self) -> list[dict]:
        return []
