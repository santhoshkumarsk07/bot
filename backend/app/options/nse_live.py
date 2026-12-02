"""Live NSE option chain (real traded premiums).

Best-effort fetch of the official NSE option-chain API for index options. NSE
serves this to browser-like clients that first obtain a session cookie; it often
blocks datacenter/CI IPs, so every failure returns a clear `available: False`
rather than raising, and the Chart Desk falls back to the model chain.

Only a generic browser User-Agent is sent — never any user or account detail.
NSE's index option-chain covers NIFTY/BANKNIFTY/FINNIFTY; SENSEX is a BSE product
and is not available here (the model chain is used for it).
"""
from __future__ import annotations

import time

try:
    import requests
    _REQ = True
except Exception:  # pragma: no cover
    _REQ = False

NSE_SYMBOLS = {"NIFTY": "NIFTY"}            # SENSEX is BSE — not served here
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/option-chain",
}
_HOME = "https://www.nseindia.com/option-chain"
_API = "https://www.nseindia.com/api/option-chain-indices?symbol={sym}"
_TTL = 20.0
_cache: dict[str, tuple[float, dict]] = {}
_session = None


def parse_chain(payload: dict, depth: int = 10, want_expiry: str | None = None) -> dict:
    """Parse NSE's option-chain JSON into {spot, expiry, rows[]} trimmed to `depth`
    strikes either side of ATM. Pure function — unit-tested offline."""
    rec = payload["records"]
    spot = float(rec["underlyingValue"])
    expiry = want_expiry or rec["expiryDates"][0]
    rows = []
    for x in rec.get("data", []):
        if x.get("expiryDate") != expiry:
            continue
        ce, pe = x.get("CE") or {}, x.get("PE") or {}
        rows.append({
            "strike": int(x["strikePrice"]),
            "ce": ce.get("lastPrice"), "pe": pe.get("lastPrice"),
            "ce_oi": ce.get("openInterest"), "pe_oi": pe.get("openInterest"),
            "ce_iv": ce.get("impliedVolatility"), "pe_iv": pe.get("impliedVolatility"),
        })
    rows.sort(key=lambda r: r["strike"])
    if rows:
        atm_i = min(range(len(rows)), key=lambda i: abs(rows[i]["strike"] - spot))
        rows = rows[max(0, atm_i - depth): atm_i + depth + 1]
    return {"source": "nse_live", "spot": round(spot, 2), "expiry": expiry, "rows": rows}


def live_chain(index: str = "NIFTY", depth: int = 10) -> dict:
    index = index.upper()
    if not _REQ:
        return {"available": False, "reason": "The 'requests' library is not installed."}
    if index not in NSE_SYMBOLS:
        return {"available": False, "reason": f"NSE live chain isn't available for {index} "
                f"(SENSEX is a BSE product). The model chain is used instead."}
    hit = _cache.get(index)
    if hit and time.time() - hit[0] < _TTL:
        return hit[1]
    global _session
    try:
        if _session is None:
            _session = requests.Session()
            _session.headers.update(_HEADERS)
        _session.get(_HOME, timeout=8)                      # prime cookies
        r = _session.get(_API.format(sym=NSE_SYMBOLS[index]), timeout=8)
        if r.status_code != 200:
            _session = None
            return {"available": False, "reason": f"NSE returned HTTP {r.status_code} "
                    f"(it often blocks non-browser/datacenter IPs)."}
        out = parse_chain(r.json(), depth=depth)
        out["available"] = True
        out["fetched_at"] = time.strftime("%H:%M:%S")
        _cache[index] = (time.time(), out)
        return out
    except Exception as e:
        _session = None
        return {"available": False, "reason": f"Could not reach NSE: {type(e).__name__}."}
