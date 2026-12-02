"""Live quote WebSocket feed.

Streams the latest prices for a set of symbols to the browser, replacing
per-minute polling with a push feed. Authenticated with the access token as a
query param (browsers cannot set WebSocket Authorization headers).

Today the server polls `market_data` (cached) every few seconds and pushes
updates — infrastructure for a real feed. To wire a true intraday tick stream,
connect your broker's market-data WebSocket (e.g. Alice Blue Feeds, Kotak Neo
live feed) here and forward its ticks to the client.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from .. import market_data
from ..security import decode_token

router = APIRouter()

PUSH_INTERVAL_SECONDS = 5


@router.websocket("/api/ws/quotes")
async def ws_quotes(
    websocket: WebSocket,
    token: str = Query(...),
    symbols: str = Query("NIFTY,BANKNIFTY,SENSEX"),
):
    if decode_token(token, "access") is None:
        await websocket.close(code=1008)  # policy violation
        return
    await websocket.accept()
    syms = [s.strip() for s in symbols.split(",") if s.strip()][:10]
    try:
        while True:
            quotes = []
            for s in syms:
                try:
                    quotes.append(await asyncio.to_thread(market_data.get_last_price, s))
                except Exception:
                    continue
            await websocket.send_json({"type": "quotes", "quotes": quotes})
            await asyncio.sleep(PUSH_INTERVAL_SECONDS)
    except WebSocketDisconnect:
        return
    except Exception:
        try:
            await websocket.close()
        except Exception:
            pass
