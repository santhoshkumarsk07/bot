import { useEffect, useState } from "react";
import { api } from "../api.js";

export default function PaperTrading() {
  const [broker, setBroker] = useState(null);
  const [positions, setPositions] = useState([]);
  const [strategies, setStrategies] = useState([]);
  const [order, setOrder] = useState({ symbol: "NIFTY", side: "BUY", quantity: 10 });
  const [quote, setQuote] = useState(null);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadAll() {
    try {
      const [b, p, s] = await Promise.all([
        api("/api/paper/broker"),
        api("/api/paper/positions"),
        api("/api/strategies"),
      ]);
      setBroker(b);
      setPositions(p);
      setStrategies(s);
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    loadAll();
  }, []);

  async function getQuote() {
    setError("");
    setQuote(null);
    try {
      setQuote(await api(`/api/market/quote?symbol=${encodeURIComponent(order.symbol)}`));
    } catch (e) {
      setError(e.message);
    }
  }

  async function placeOrder(e) {
    e.preventDefault();
    setError("");
    setMsg("");
    setBusy(true);
    try {
      const o = await api("/api/paper/order", { method: "POST", body: order });
      setMsg(
        `Order #${o.id}: ${o.status}` +
          (o.average_price ? ` — ${o.side} ${o.filled_quantity} ${o.symbol} @ ${o.average_price}` : "") +
          (o.status !== "FILLED" && o.status_message ? ` (${o.status_message})` : "")
      );
      await loadAll();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function closePosition(id) {
    setError("");
    try {
      const o = await api(`/api/paper/close/${id}`, { method: "POST" });
      setMsg(
        o.status === "FILLED"
          ? `Close order filled @ ${o.average_price}`
          : `Close order: ${o.status} (${o.status_message})`
      );
      await loadAll();
    } catch (e) {
      setError(e.message);
    }
  }

  async function runStrategy(id) {
    setError("");
    setMsg("");
    try {
      const r = await api(`/api/paper/run-strategy/${id}`, { method: "POST" });
      setMsg(
        `Signal: ${r.signal.toUpperCase()} → ${r.action.replace(/_/g, " ")}` +
          (r.order ? ` (order #${r.order.id} ${r.order.status})` : "")
      );
      await loadAll();
    } catch (e) {
      setError(e.message);
    }
  }

  const set = (k, v) => setOrder((o) => ({ ...o, [k]: v }));

  return (
    <div>
      <div className="page-head">
        <h1>Trade</h1>
        <p>Simulated live trading: orders fill at the latest real price and feed your dashboard P&L.</p>
      </div>

      {broker && (
        <div className={`alert ${broker.live_enabled ? "alert-warn" : "alert-info"}`}>
          <strong>Broker:</strong> {broker.provider} ({broker.mode}). {broker.note}
        </div>
      )}
      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert alert-info">{msg}</div>}

      <section className="panel">
        <div className="panel-head"><h2>Quick order</h2></div>
        <form onSubmit={placeOrder}>
          <div className="form-grid">
            <label>Symbol
              <input value={order.symbol} onChange={(e) => set("symbol", e.target.value.toUpperCase())} required />
            </label>
            <label>Side
              <div className="seg" role="group">
                <button type="button" className={order.side === "BUY" ? "active" : ""}
                  style={order.side === "BUY" ? { background: "var(--up)" } : {}}
                  onClick={() => set("side", "BUY")}>BUY</button>
                <button type="button" className={order.side === "SELL" ? "active" : ""}
                  style={order.side === "SELL" ? { background: "var(--down)" } : {}}
                  onClick={() => set("side", "SELL")}>SELL</button>
              </div>
            </label>
            <label>Quantity
              <input type="number" min="1" value={order.quantity} onChange={(e) => set("quantity", Number(e.target.value))} />
            </label>
          </div>
          <div className="form-actions">
            <button className={`btn ${order.side === "BUY" ? "btn-buy" : "btn-sell"}`} disabled={busy}>
              {busy ? "Placing…" : `Place ${order.side}`}
            </button>
            <button type="button" className="btn btn-ghost" onClick={getQuote}>Get live quote</button>
            {quote && (
              <span className="mono" style={{ fontSize: 13 }}>
                {quote.resolved}: <strong>{quote.price}</strong>{" "}
                <span className={`badge badge-${quote.source === "yfinance" ? "source" : "synthetic"}`}>
                  {quote.source === "yfinance" ? "LIVE" : "SIM"}
                </span>
              </span>
            )}
          </div>
        </form>
      </section>

      <section className="panel">
        <div className="panel-head"><h2>Run a strategy signal now</h2></div>
        <p className="panel-sub">Evaluates the latest signal on real data and opens/closes a position accordingly.</p>
        {strategies.length === 0 ? (
          <p className="muted">No saved strategies.</p>
        ) : (
          <table className="table">
            <thead>
              <tr><th>Name</th><th>Symbol</th><th>Strategy</th><th className="num">Qty</th><th></th></tr>
            </thead>
            <tbody>
              {strategies.map((s) => (
                <tr key={s.id}>
                  <td style={{ fontWeight: 600 }}>{s.name}</td>
                  <td>{s.symbol}</td>
                  <td className="muted">{s.strategy_type}</td>
                  <td className="num">{s.quantity}</td>
                  <td><button className="btn btn-small btn-primary" onClick={() => runStrategy(s.id)}>Run signal</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Open positions</h2>
          <span className="badge badge-open">{positions.length} live</span>
        </div>
        {positions.length === 0 ? (
          <p className="muted">No open positions.</p>
        ) : (
          <table className="table">
            <thead>
              <tr><th>Symbol</th><th>Side</th><th className="num">Qty</th><th className="num">Entry</th><th>Opened</th><th></th></tr>
            </thead>
            <tbody>
              {positions.map((p) => (
                <tr key={p.id}>
                  <td style={{ fontWeight: 600 }}>{p.symbol}</td>
                  <td><span className={`badge badge-${p.side.toLowerCase()}`}>{p.side}</span></td>
                  <td className="num">{p.quantity}</td>
                  <td className="num">{p.entry_price}</td>
                  <td className="muted">{new Date(p.opened_at).toLocaleDateString()}</td>
                  <td><button className="btn btn-small btn-danger" onClick={() => closePosition(p.id)}>Close</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
