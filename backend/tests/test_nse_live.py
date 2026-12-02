"""NSE live option-chain parsing (offline — no network)."""
from app.options.nse_live import live_chain, parse_chain

_PAYLOAD = {
    "records": {
        "underlyingValue": 25610.0,
        "expiryDates": ["04-Dec-2026", "11-Dec-2026"],
        "data": [
            {"strikePrice": 25500, "expiryDate": "04-Dec-2026",
             "CE": {"lastPrice": 180.5, "openInterest": 1200, "impliedVolatility": 15.2},
             "PE": {"lastPrice": 92.0, "openInterest": 900, "impliedVolatility": 14.8}},
            {"strikePrice": 25600, "expiryDate": "04-Dec-2026",
             "CE": {"lastPrice": 120.0, "openInterest": 2000, "impliedVolatility": 14.9},
             "PE": {"lastPrice": 130.0, "openInterest": 2100, "impliedVolatility": 14.7}},
            {"strikePrice": 25700, "expiryDate": "04-Dec-2026",
             "CE": {"lastPrice": 70.0, "openInterest": 1500, "impliedVolatility": 15.0},
             "PE": {"lastPrice": 185.0, "openInterest": 800, "impliedVolatility": 15.3}},
            {"strikePrice": 25600, "expiryDate": "11-Dec-2026",  # other expiry — excluded
             "CE": {"lastPrice": 250.0}, "PE": {"lastPrice": 240.0}},
        ],
    }
}


def test_parse_chain_selects_nearest_expiry_and_fields():
    out = parse_chain(_PAYLOAD, depth=10)
    assert out["source"] == "nse_live" and out["spot"] == 25610.0
    assert out["expiry"] == "04-Dec-2026"
    strikes = [r["strike"] for r in out["rows"]]
    assert strikes == [25500, 25600, 25700]           # sorted, only the near expiry
    atm = next(r for r in out["rows"] if r["strike"] == 25600)
    assert atm["ce"] == 120.0 and atm["pe"] == 130.0 and atm["ce_oi"] == 2000


def test_parse_chain_trims_around_atm():
    out = parse_chain(_PAYLOAD, depth=1)
    assert [r["strike"] for r in out["rows"]] == [25500, 25600, 25700]  # ATM ±1


def test_live_chain_sensex_is_unavailable_without_network():
    r = live_chain("SENSEX")
    assert r["available"] is False and "BSE" in r["reason"]
