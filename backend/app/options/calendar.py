"""Indian index-options trading calendar.

Handles market hours (09:15–15:30 IST, weekdays), an editable exchange-holiday
list, trading-day arithmetic, and weekly-expiry selection.

Expiry weekday is configurable per index. Per the product spec the defaults are
Nifty on Tuesday and Sensex on Thursday. When an expiry falls on a holiday, the
expiry rolls back to the previous trading day.

IST is a fixed +05:30 offset (India observes no DST), so no tz database is
required.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)

# Weekday ints: Mon=0 … Sun=6.
EXPIRY_WEEKDAY = {"NIFTY": 1, "SENSEX": 3}  # Tue, Thu — configurable.

# Official NSE/BSE weekday trading-holiday calendar (equity & equity-derivatives;
# the two exchanges share one list). Weekend holidays and settlement-only holidays
# are omitted because they do not change trading-day arithmetic. Muhurat/special
# sessions are not closures. Source: exchange calendars (verify against the NSE/BSE
# circulars each year). 2027 is published late in 2026 — add it here or via Settings.
NSE_BSE_TRADING_HOLIDAYS: dict[str, str] = {
    "2026-01-15": "Municipal Corporation Elections (Maharashtra)",
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Eid",
    "2026-06-26": "Moharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali-Balipratipada",
    "2026-11-24": "Guru Nanak Jayanti",
    "2026-12-25": "Christmas",
}


def baseline_holiday_dates() -> set[date]:
    return {date.fromisoformat(k) for k in NSE_BSE_TRADING_HOLIDAYS}


class TradingCalendar:
    def __init__(self, holidays: set[date] | None = None,
                 expiry_weekday: dict[str, int] | None = None):
        self.holidays = set(holidays) if holidays is not None else baseline_holiday_dates()
        self.expiry_weekday = dict(expiry_weekday or EXPIRY_WEEKDAY)

    def set_holidays(self, holidays: set[date]) -> None:
        self.holidays = set(holidays)

    def set_expiry_weekday(self, mapping: dict[str, int]) -> None:
        self.expiry_weekday = {k.upper(): int(v) for k, v in mapping.items()}

    # ---- hours ----
    @staticmethod
    def now_ist() -> datetime:
        return datetime.now(IST)

    def is_trading_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def is_market_open(self, dt: datetime | None = None) -> bool:
        dt = dt or self.now_ist()
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        dt = dt.astimezone(IST)
        if not self.is_trading_day(dt.date()):
            return False
        return MARKET_OPEN <= dt.time() <= MARKET_CLOSE

    # ---- trading-day arithmetic ----
    def previous_trading_day(self, d: date) -> date:
        cur = d - timedelta(days=1)
        while not self.is_trading_day(cur):
            cur -= timedelta(days=1)
        return cur

    def next_trading_day(self, d: date) -> date:
        cur = d + timedelta(days=1)
        while not self.is_trading_day(cur):
            cur += timedelta(days=1)
        return cur

    def roll_to_trading_day(self, d: date) -> date:
        """If d is a holiday/weekend, roll BACK to the previous trading day."""
        cur = d
        while not self.is_trading_day(cur):
            cur -= timedelta(days=1)
        return cur

    # ---- expiry ----
    def _weekday_on_or_after(self, start: date, weekday: int) -> date:
        delta = (weekday - start.weekday()) % 7
        return start + timedelta(days=delta)

    def next_weekly_expiry(self, index: str, as_of: date | None = None) -> date:
        """Next valid weekly expiry for the index on/after `as_of`.

        If the natural expiry day is a holiday, roll back to the prior trading
        day. If that rolled date is already on/before `as_of`, use the following
        week's expiry.
        """
        index = index.upper()
        if index not in self.expiry_weekday:
            raise ValueError(f"No expiry weekday configured for '{index}'.")
        as_of = as_of or self.now_ist().date()
        wd = self.expiry_weekday[index]

        candidate = self._weekday_on_or_after(as_of, wd)
        expiry = self.roll_to_trading_day(candidate)
        # The rolled-back expiry must still be in the future (tradeable).
        if expiry < as_of:
            candidate = candidate + timedelta(days=7)
            expiry = self.roll_to_trading_day(candidate)
        return expiry

    def weekly_expiries(self, index: str, count: int, as_of: date | None = None) -> list[date]:
        """The next `count` weekly expiries."""
        out: list[date] = []
        cur = as_of or self.now_ist().date()
        for _ in range(count):
            e = self.next_weekly_expiry(index, cur)
            out.append(e)
            cur = e + timedelta(days=1)
        return out


# A module-level default instance, seeded with the official holiday calendar.
# The app overlays saved Settings edits (custom/removed holidays, expiry days)
# onto this instance at startup and whenever Settings are saved.
default_calendar = TradingCalendar()
