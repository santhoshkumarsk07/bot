"""Trading calendar (real NSE/BSE holidays) + Settings overlay."""
from datetime import date

import pytest

from app.options.calendar import EXPIRY_WEEKDAY, baseline_holiday_dates, default_calendar


@pytest.fixture(autouse=True)
def _restore_calendar():
    """Keep the global calendar pristine across these mutating tests."""
    yield
    default_calendar.set_holidays(baseline_holiday_dates())
    default_calendar.set_expiry_weekday(EXPIRY_WEEKDAY)


def test_baseline_holidays_are_not_trading_days():
    assert default_calendar.is_trading_day(date(2026, 1, 26)) is False  # Republic Day
    assert default_calendar.is_trading_day(date(2026, 12, 25)) is False  # Christmas
    assert default_calendar.is_trading_day(date(2026, 12, 2)) is True    # ordinary Wednesday


def test_weekly_expiry_never_lands_on_a_holiday():
    for ix in ("NIFTY", "SENSEX"):
        for e in default_calendar.weekly_expiries(ix, 10, as_of=date(2026, 1, 1)):
            assert default_calendar.is_trading_day(e), f"{ix} expiry {e} is a holiday"


def test_settings_get_exposes_calendar_and_integrations(auth_client):
    client, h = auth_client
    s = client.get("/api/options/settings", headers=h).json()
    assert any(r["source"] == "baseline" and r["date"] == "2026-01-26" for r in s["holidays"])
    assert s["expiry_weekday"]["NIFTY"] == 1 and s["expiry_weekday"]["SENSEX"] == 3
    assert "telegram" in s["integrations"] and "ai" in s["integrations"]
    assert s["charges"]["gst_pct"] == 18.0


def test_admin_can_add_custom_and_toggle_baseline(auth_client):
    client, h = auth_client
    # add a custom holiday → becomes a non-trading day
    r = client.post("/api/options/settings/holidays/custom",
                    json={"date": "2026-12-15", "name": "Test closure"}, headers=h)
    assert r.status_code == 200
    assert default_calendar.is_trading_day(date(2026, 12, 15)) is False

    # remove it → trading day again
    client.delete("/api/options/settings/holidays/custom/2026-12-15", headers=h)
    assert default_calendar.is_trading_day(date(2026, 12, 15)) is True

    # switch a baseline holiday off → it becomes a trading day
    client.post("/api/options/settings/holidays/baseline/toggle",
                json={"date": "2026-12-25", "active": False}, headers=h)
    assert default_calendar.is_trading_day(date(2026, 12, 25)) is True


def test_admin_can_change_expiry_weekday(auth_client):
    client, h = auth_client
    r = client.put("/api/options/settings/expiry", json={"NIFTY": 3}, headers=h)
    assert r.status_code == 200 and r.json()["expiry_weekday"]["NIFTY"] == 3
    assert default_calendar.expiry_weekday["NIFTY"] == 3


def test_non_admin_cannot_edit_settings(client):
    import uuid
    admin_email = f"a_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/signup", json={"name": "A", "email": admin_email, "password": "secret123"})
    ah = {"Authorization": f"Bearer {r.json()['access_token']}"}
    vemail = f"v_{uuid.uuid4().hex[:8]}@example.com"
    client.post("/api/org/members", json={"name": "V", "email": vemail, "password": "secret123", "role": "viewer"}, headers=ah)
    vtok = client.post("/api/auth/login", json={"email": vemail, "password": "secret123"}).json()["access_token"]
    resp = client.post("/api/options/settings/holidays/custom", json={"date": "2026-07-01", "name": "x"},
                       headers={"Authorization": f"Bearer {vtok}"})
    assert resp.status_code == 403
