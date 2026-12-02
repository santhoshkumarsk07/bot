from fastapi import APIRouter, Depends, HTTPException, Query, status

from .. import market_data
from ..deps import get_current_user
from ..models import User
from ..schemas import QuoteOut

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/quote", response_model=QuoteOut)
def quote(
    symbol: str = Query(min_length=1, max_length=40),
    current_user: User = Depends(get_current_user),
):
    try:
        return market_data.get_last_price(symbol)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not fetch a quote for '{symbol}': {e}",
        )


@router.get("/candles")
def candles(
    symbol: str = Query(min_length=1, max_length=40),
    interval: str = Query(default="1d"),
    limit: int = Query(default=400, ge=20, le=1500),
    current_user: User = Depends(get_current_user),
):
    """OHLC(V) candles for the TradingView-style chart (real data via yfinance)."""
    try:
        return market_data.get_candles(symbol, interval=interval, limit=limit)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                            detail=f"Could not fetch candles for '{symbol}': {e}")


# Curated universe for the chart's symbol picker. Any Yahoo ticker also works.
_UNIVERSE = {
    "Indices": [
        {"s": "NIFTY", "n": "Nifty 50"}, {"s": "SENSEX", "n": "BSE Sensex"},
        {"s": "BANKNIFTY", "n": "Nifty Bank"}, {"s": "FINNIFTY", "n": "Nifty Financial"},
        {"s": "^INDIAVIX", "n": "India VIX"}, {"s": "^NSEMDCP50", "n": "Nifty Midcap 50"},
    ],
    "Nifty majors": [
        {"s": "RELIANCE.NS", "n": "Reliance"}, {"s": "TCS.NS", "n": "TCS"},
        {"s": "HDFCBANK.NS", "n": "HDFC Bank"}, {"s": "ICICIBANK.NS", "n": "ICICI Bank"},
        {"s": "INFY.NS", "n": "Infosys"}, {"s": "SBIN.NS", "n": "State Bank"},
        {"s": "BHARTIARTL.NS", "n": "Bharti Airtel"}, {"s": "ITC.NS", "n": "ITC"},
        {"s": "LT.NS", "n": "Larsen & Toubro"}, {"s": "HINDUNILVR.NS", "n": "HUL"},
        {"s": "KOTAKBANK.NS", "n": "Kotak Bank"}, {"s": "AXISBANK.NS", "n": "Axis Bank"},
        {"s": "BAJFINANCE.NS", "n": "Bajaj Finance"}, {"s": "MARUTI.NS", "n": "Maruti"},
        {"s": "TATAMOTORS.NS", "n": "Tata Motors"}, {"s": "SUNPHARMA.NS", "n": "Sun Pharma"},
    ],
    "Global": [
        {"s": "AAPL", "n": "Apple"}, {"s": "MSFT", "n": "Microsoft"},
        {"s": "NVDA", "n": "NVIDIA"}, {"s": "GOOGL", "n": "Alphabet"},
        {"s": "BTC-USD", "n": "Bitcoin"}, {"s": "^GSPC", "n": "S&P 500"},
    ],
}


@router.get("/universe")
def universe(current_user: User = Depends(get_current_user)):
    """Grouped symbol picker for the chart. Any Yahoo ticker can also be typed."""
    return {
        "groups": _UNIVERSE,
        "intervals": ["1m", "5m", "15m", "30m", "1h", "1d", "1wk"],
        "note": "Type any Yahoo ticker: NSE '.NS', BSE '.BO', US bare, crypto '-USD'.",
    }


@router.get("/symbols")
def symbols(current_user: User = Depends(get_current_user)):
    """Friendly aliases the app understands, plus guidance on raw tickers."""
    return {
        "aliases": market_data.SYMBOL_ALIASES,
        "note": (
            "You can also use any Yahoo Finance ticker directly: NSE stocks end in "
            "'.NS' (e.g. RELIANCE.NS, TCS.NS), BSE in '.BO', US tickers are bare "
            "(AAPL, MSFT), crypto like BTC-USD."
        ),
    }
