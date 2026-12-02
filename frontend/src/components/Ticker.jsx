import { useEffect, useRef, useState } from "react";
import { api, getToken } from "../api.js";

const SYMBOLS = ["NIFTY", "BANKNIFTY", "SENSEX"];

export default function Ticker() {
  const [quotes, setQuotes] = useState([]);
  const [live, setLive] = useState(false);
  const prev = useRef({});
  const [flash, setFlash] = useState({});

  function apply(next) {
    const f = {};
    for (const q of next) {
      const before = prev.current[q.symbol];
      if (before !== undefined && q.price !== before) {
        f[q.symbol] = q.price > before ? "up" : "down";
      }
      prev.current[q.symbol] = q.price;
    }
    setFlash(f);
    setQuotes(next);
  }

  useEffect(() => {
    let ws;
    let pollTimer;
    let alive = true;

    // Instant first paint via REST.
    Promise.all(
      SYMBOLS.map((s) => api(`/api/market/quote?symbol=${s}`).catch(() => null))
    ).then((r) => alive && apply(r.filter(Boolean)));

    // Live updates via WebSocket, with polling fallback.
    try {
      const token = getToken();
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(
        `${proto}://${location.host}/api/ws/quotes?token=${token}&symbols=${SYMBOLS.join(",")}`
      );
      ws.onopen = () => alive && setLive(true);
      ws.onmessage = (e) => {
        const d = JSON.parse(e.data);
        if (d.quotes && alive) apply(d.quotes);
      };
      ws.onclose = () => {
        if (!alive) return;
        setLive(false);
        startPolling();
      };
      ws.onerror = () => ws && ws.close();
    } catch {
      startPolling();
    }

    function startPolling() {
      if (pollTimer) return;
      pollTimer = setInterval(() => {
        Promise.all(
          SYMBOLS.map((s) => api(`/api/market/quote?symbol=${s}`).catch(() => null))
        ).then((r) => alive && apply(r.filter(Boolean)));
      }, 60000);
    }

    return () => {
      alive = false;
      if (ws) ws.close();
      if (pollTimer) clearInterval(pollTimer);
    };
  }, []);

  if (quotes.length === 0) return <div className="ticker-strip" />;

  return (
    <div className="ticker-strip">
      {quotes.map((q) => (
        <div className="ticker-item" key={q.symbol}>
          <span className="ticker-sym">{q.symbol}</span>
          <span
            className={`ticker-price ${flash[q.symbol] === "up" ? "pos" : flash[q.symbol] === "down" ? "neg" : ""}`}
          >
            {q.price.toLocaleString("en-IN", { maximumFractionDigits: 2 })}
          </span>
          <span className={`badge badge-${q.source === "yfinance" ? "source" : "synthetic"}`}>
            {q.source === "yfinance" ? (live ? "LIVE" : "DATA") : "SIM"}
          </span>
        </div>
      ))}
    </div>
  );
}
