"""Index-options instruments and strike selection.

Defines the tradeable indices and how a strategy picks a strike. Per the spec,
strikes are chosen by a target PREMIUM range (e.g. "nearest strike whose premium
is ~₹200"), not only ATM. A `BrokerAdapter` resolves (index, expiry, strike,
CE/PE) to a broker security id; this module stays broker-agnostic.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class IndexSpec:
    name: str            # NIFTY | SENSEX
    exchange: str        # NSE | BSE
    segment: str         # NFO | BFO (F&O segment)
    lot_size: int
    strike_step: int     # distance between adjacent strikes


INDICES: dict[str, IndexSpec] = {
    "NIFTY": IndexSpec("NIFTY", "NSE", "NFO", lot_size=75, strike_step=50),
    "SENSEX": IndexSpec("SENSEX", "BSE", "BFO", lot_size=20, strike_step=100),
}


def index_spec(name: str) -> IndexSpec:
    key = name.upper()
    if key not in INDICES:
        raise ValueError(f"Unsupported index '{name}'. Supported: {list(INDICES)}")
    return INDICES[key]


@dataclass(frozen=True)
class OptionContract:
    index: str
    expiry: date
    strike: int
    option_type: str     # CE | PE

    @property
    def symbol(self) -> str:
        return f"{self.index} {self.expiry:%d%b%y} {self.strike} {self.option_type}".upper()


def atm_strike(index: str, spot: float) -> int:
    step = index_spec(index).strike_step
    return int(round(spot / step) * step)


def strike_range(index: str, spot: float, depth: int = 15) -> list[int]:
    """Strikes from `depth` steps below to above the ATM strike."""
    step = index_spec(index).strike_step
    atm = atm_strike(index, spot)
    return [atm + i * step for i in range(-depth, depth + 1)]


def select_by_premium(
    index: str,
    option_type: str,
    expiry: date,
    spot: float,
    target_premium: float,
    premium_fn,
    depth: int = 20,
) -> tuple[OptionContract, float]:
    """Pick the strike whose premium is closest to `target_premium`.

    `premium_fn(contract) -> premium` is supplied by the data source (synthetic
    model or a live option chain), so this logic is identical for paper and live.
    Returns (contract, premium).
    """
    option_type = option_type.upper()
    best: tuple[OptionContract, float] | None = None
    best_diff = float("inf")
    for strike in strike_range(index, spot, depth):
        contract = OptionContract(index.upper(), expiry, strike, option_type)
        try:
            prem = premium_fn(contract)
        except Exception:
            continue
        if prem is None or prem <= 0:
            continue
        diff = abs(prem - target_premium)
        if diff < best_diff:
            best_diff = diff
            best = (contract, prem)
    if best is None:
        raise ValueError(
            f"No {option_type} strike found near premium ₹{target_premium} for {index}."
        )
    return best
