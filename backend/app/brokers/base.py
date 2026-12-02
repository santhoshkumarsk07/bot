"""Broker adapter interface.

Every broker (paper or live) implements `BrokerClient`. The OMS talks only to
this interface, so adding a broker never touches order-management or strategy
code. Order placement returns a normalized `OrderResult` regardless of broker.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class BrokerError(RuntimeError):
    """Expected, user-facing broker failure (rejection, auth, config)."""


@dataclass
class OrderRequest:
    symbol: str
    side: str            # BUY | SELL
    quantity: int
    order_type: str = "MARKET"   # MARKET | LIMIT
    product: str = "MIS"         # MIS | CNC | NRML
    limit_price: float | None = None
    client_order_id: str = ""
    strategy_id: int | None = None


@dataclass
class OrderResult:
    broker_order_id: str | None
    status: str                 # SUBMITTED | FILLED | PARTIAL | REJECTED | CANCELLED
    filled_quantity: int = 0
    average_price: float | None = None
    message: str = ""
    raw: dict = field(default_factory=dict)


class BrokerClient(ABC):
    provider: str = "broker"
    mode: str = "unknown"       # paper | live
    supports_live: bool = False

    @abstractmethod
    def connect(self) -> dict:
        """Authenticate / establish a session. Returns a status dict."""

    @abstractmethod
    def quote(self, symbol: str) -> dict:
        """Latest price: {symbol, resolved, source, price, as_of}."""

    @abstractmethod
    def place_order(self, req: OrderRequest) -> OrderResult: ...

    @abstractmethod
    def cancel_order(self, broker_order_id: str) -> OrderResult: ...

    @abstractmethod
    def order_status(self, broker_order_id: str) -> OrderResult: ...

    @abstractmethod
    def positions(self) -> list[dict]: ...

    def funds(self) -> dict:
        return {"available": None, "note": "not implemented for this broker"}
