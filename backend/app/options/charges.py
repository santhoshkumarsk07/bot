"""Indian options trading charges.

Computes total statutory + brokerage charges for an index-options trade so that
P&L is always reported net of costs. All rates are configurable (Settings), with
defaults reflecting typical discount-broker options rates as of the spec date.
These are approximations — verify against your broker's contract note and update
`ChargeConfig`.

Charge components (options):
  - brokerage: flat per executed order (buy and sell legs each count)
  - STT: on the SELL side of options, on premium
  - exchange transaction charge: on premium turnover (NSE/BSE differ)
  - SEBI turnover fee: on premium turnover
  - stamp duty: on the BUY side, on premium
  - GST: on (brokerage + exchange txn + SEBI fee)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ChargeConfig:
    brokerage_per_order: float = 20.0        # flat ₹ per executed order
    stt_sell_pct: float = 0.1                 # % of sell premium turnover (options)
    exchange_txn_pct_nse: float = 0.03503     # % of premium turnover (NSE options)
    exchange_txn_pct_bse: float = 0.0325      # % of premium turnover (BSE options)
    sebi_fee_pct: float = 0.0001              # % of turnover
    stamp_duty_buy_pct: float = 0.003         # % of buy premium turnover
    gst_pct: float = 18.0                     # % on (brokerage + txn + sebi)


DEFAULT_CHARGES = ChargeConfig()


@dataclass
class ChargeBreakdown:
    brokerage: float
    stt: float
    exchange_txn: float
    sebi_fee: float
    stamp_duty: float
    gst: float
    total: float


def _exchange(index: str, cfg: ChargeConfig) -> float:
    # Nifty options trade on NSE F&O, Sensex options on BSE F&O.
    return cfg.exchange_txn_pct_bse if index.upper() == "SENSEX" else cfg.exchange_txn_pct_nse


def round_trip_charges(
    *,
    index: str,
    entry_premium: float,
    exit_premium: float,
    quantity: int,
    cfg: ChargeConfig = DEFAULT_CHARGES,
) -> ChargeBreakdown:
    """Charges for a complete buy→sell options round trip (one position).

    `quantity` is the total number of option units (lots × lot size).
    """
    buy_turnover = entry_premium * quantity
    sell_turnover = exit_premium * quantity
    turnover = buy_turnover + sell_turnover

    brokerage = cfg.brokerage_per_order * 2  # entry + exit orders
    stt = sell_turnover * cfg.stt_sell_pct / 100.0
    exch_pct = _exchange(index, cfg)
    exchange_txn = turnover * exch_pct / 100.0
    sebi_fee = turnover * cfg.sebi_fee_pct / 100.0
    stamp_duty = buy_turnover * cfg.stamp_duty_buy_pct / 100.0
    gst = (brokerage + exchange_txn + sebi_fee) * cfg.gst_pct / 100.0

    total = brokerage + stt + exchange_txn + sebi_fee + stamp_duty + gst
    return ChargeBreakdown(
        brokerage=round(brokerage, 2),
        stt=round(stt, 2),
        exchange_txn=round(exchange_txn, 2),
        sebi_fee=round(sebi_fee, 2),
        stamp_duty=round(stamp_duty, 2),
        gst=round(gst, 2),
        total=round(total, 2),
    )


def net_pnl(
    *,
    index: str,
    side: str,            # "CE" or "PE" — both are BUY entries in this spec
    entry_premium: float,
    exit_premium: float,
    quantity: int,
    cfg: ChargeConfig = DEFAULT_CHARGES,
) -> dict:
    """Gross and net P&L for a long-option round trip."""
    gross = (exit_premium - entry_premium) * quantity
    charges = round_trip_charges(
        index=index, entry_premium=entry_premium, exit_premium=exit_premium,
        quantity=quantity, cfg=cfg,
    )
    return {
        "gross_pnl": round(gross, 2),
        "charges": charges.total,
        "net_pnl": round(gross - charges.total, 2),
        "breakdown": charges,
    }
