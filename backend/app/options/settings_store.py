"""Runtime settings overlay for the calendar and expiry config.

The baseline holiday list lives in `calendar.py`. The Settings page edits a thin
overlay — custom holidays added, baseline holidays switched off, expiry weekdays
changed — persisted as one AppConfig row and re-applied to the live calendar.
Secrets are never stored here; they stay in .env.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from ..models import AppConfig
from .calendar import (
    EXPIRY_WEEKDAY,
    NSE_BSE_TRADING_HOLIDAYS,
    baseline_holiday_dates,
    default_calendar,
)

CAL_KEY = "calendar"
_DEFAULT = {"custom": {}, "removed": [], "expiry_weekday": {}}


def _load(db: Session) -> dict:
    row = db.get(AppConfig, CAL_KEY)
    cfg = dict(_DEFAULT)
    if row and isinstance(row.value, dict):
        cfg = {**_DEFAULT, **row.value}
    return cfg


def _save(db: Session, cfg: dict) -> None:
    row = db.get(AppConfig, CAL_KEY)
    if row:
        row.value = cfg
    else:
        db.add(AppConfig(key=CAL_KEY, value=cfg))
    db.commit()
    apply_to_calendar(db)


def apply_to_calendar(db: Session) -> None:
    """Rebuild the live calendar from baseline ± overlay. Idempotent."""
    cfg = _load(db)
    removed = {date.fromisoformat(d) for d in cfg.get("removed", [])}
    custom = {date.fromisoformat(d) for d in cfg.get("custom", {})}
    default_calendar.set_holidays((baseline_holiday_dates() - removed) | custom)
    merged = {**EXPIRY_WEEKDAY, **{k.upper(): int(v) for k, v in cfg.get("expiry_weekday", {}).items()}}
    default_calendar.set_expiry_weekday(merged)


def holidays_view(db: Session) -> list[dict]:
    cfg = _load(db)
    removed = set(cfg.get("removed", []))
    custom = cfg.get("custom", {})
    rows = [{"date": iso, "name": name, "source": "baseline", "active": iso not in removed}
            for iso, name in NSE_BSE_TRADING_HOLIDAYS.items()]
    rows += [{"date": iso, "name": name or "Custom holiday", "source": "custom", "active": True}
             for iso, name in custom.items()]
    rows.sort(key=lambda r: r["date"])
    return rows


def expiry_view(db: Session) -> dict[str, int]:
    cfg = _load(db)
    return {**EXPIRY_WEEKDAY, **{k.upper(): int(v) for k, v in cfg.get("expiry_weekday", {}).items()}}


def _valid_iso(d: str) -> date:
    try:
        return date.fromisoformat(d)
    except ValueError:
        raise ValueError("date must be an ISO date (YYYY-MM-DD).")


def add_custom_holiday(db: Session, iso: str, name: str) -> None:
    _valid_iso(iso)
    cfg = _load(db)
    custom = dict(cfg.get("custom", {}))
    custom[iso] = name or "Custom holiday"
    cfg["custom"] = custom
    _save(db, cfg)


def remove_custom_holiday(db: Session, iso: str) -> None:
    cfg = _load(db)
    custom = dict(cfg.get("custom", {}))
    if iso not in custom:
        raise ValueError("No such custom holiday.")
    del custom[iso]
    cfg["custom"] = custom
    _save(db, cfg)


def toggle_baseline_holiday(db: Session, iso: str, active: bool) -> None:
    if iso not in NSE_BSE_TRADING_HOLIDAYS:
        raise ValueError("Not a baseline holiday.")
    cfg = _load(db)
    removed = set(cfg.get("removed", []))
    if active:
        removed.discard(iso)
    else:
        removed.add(iso)
    cfg["removed"] = sorted(removed)
    _save(db, cfg)


def set_expiry_weekdays(db: Session, mapping: dict) -> None:
    cfg = _load(db)
    ew = dict(cfg.get("expiry_weekday", {}))
    for k, v in mapping.items():
        iv = int(v)
        if not 0 <= iv <= 4:
            raise ValueError("Expiry weekday must be Mon–Fri (0–4).")
        ew[k.upper()] = iv
    cfg["expiry_weekday"] = ew
    _save(db, cfg)
