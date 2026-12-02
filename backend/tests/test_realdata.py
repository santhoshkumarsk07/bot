"""Real-data provider math — exercised offline (no network calls)."""
from datetime import date

from app.options.realdata import RealOptionsProvider
from app.options.synthetic import MINUTES_PER_SESSION


def test_5m_bars_expand_to_exact_ohlc_per_engine_bar():
    p = RealOptionsProvider()
    bars = [(100.0, 110.0, 95.0, 105.0), (105.0, 108.0, 101.0, 102.0)]
    path = p._path_from_5m(bars)
    assert len(path) == MINUTES_PER_SESSION
    # first engine 5-min window must reproduce the real bar's O/H/L/C
    first = path[0:5]
    assert first[0] == 100.0 and first[-1] == 105.0
    assert max(first) == 110.0 and min(first) == 95.0
    # tail is forward-filled with the last close
    assert path[-1] == 102.0


def test_bridge_pins_real_open_and_close_and_stays_in_range():
    p = RealOptionsProvider()
    o, h, l, c = 24000.0, 24180.0, 23900.0, 24050.0
    path = p._bridge("NIFTY", date(2026, 6, 15), o, h, l, c)
    assert len(path) == MINUTES_PER_SESSION
    assert path[0] == o and path[-1] == c
    assert path.min() >= l - 0.01 and path.max() <= h + 0.01
    # deterministic: same inputs replay identically
    again = p._bridge("NIFTY", date(2026, 6, 15), o, h, l, c)
    assert (path == again).all()


def test_day_path_falls_back_to_synthetic_when_no_real_data(monkeypatch):
    p = RealOptionsProvider()
    monkeypatch.setattr(p, "_intraday", lambda index: {})
    monkeypatch.setattr(p, "_daily", lambda index: {})
    d = date(2026, 6, 15)
    path = p._day_path("NIFTY", d)
    assert len(path) == MINUTES_PER_SESSION
    assert p.day_source("NIFTY", d) == "synthetic"
