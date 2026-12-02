import { useEffect, useState } from "react";
import { api } from "../api.js";

function statusBadge(status) {
  return `badge-${status.toLowerCase()}`;
}

export default function Orders() {
  const [orders, setOrders] = useState([]);
  const [form, setForm] = useState({
    symbol: "NIFTY", side: "BUY", quantity: 10,
    order_type: "MARKET", limit_price: "", product: "MIS",
  });
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setOrders(await api("/api/orders?limit=100"));
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);

  const update = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  async function place(e) {
    e.preventDefault();
    setError("");
    setMsg("");
    setBusy(true);
    try {
      const body = {
        symbol: form.symbol, side: form.side, quantity: Number(form.quantity),
        order_type: form.order_type, product: form.product,
        limit_price: form.order_type === "LIMIT" ? Number(form.limit_price) : null,
      };
      const o = await api("/api/orders", { method: "POST", body });
      setMsg(
        `Order #${o.id}: ${o.status}` +
          (o.average_price ? ` @ ${o.average_price}` : "") +
          (o.status_message ? ` — ${o.status_message}` : "")
      );
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function cancel(id) {
    setError("");
    try {
      await api(`/api/orders/${id}/cancel`, { method: "POST" });
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div>
      <div className="page-head">
        <h1>Orders</h1>
        <p>Every order is routed through the risk engine and the active broker, with a full audit trail.</p>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert alert-info">{msg}</div>}

      <section className="panel">
        <div className="panel-head"><h2>Order ticket</h2></div>
        <form onSubmit={place}>
          <div className="form-grid">
            <label>Symbol
              <input value={form.symbol} onChange={(e) => update("symbol", e.target.value.toUpperCase())} required />
            </label>
            <label>Side
              <div className="seg" role="group">
                <button type="button" className={form.side === "BUY" ? "active" : ""}
                  style={form.side === "BUY" ? { background: "var(--up)" } : {}}
                  onClick={() => update("side", "BUY")}>BUY</button>
                <button type="button" className={form.side === "SELL" ? "active" : ""}
                  style={form.side === "SELL" ? { background: "var(--down)" } : {}}
                  onClick={() => update("side", "SELL")}>SELL</button>
              </div>
            </label>
            <label>Quantity
              <input type="number" min="1" value={form.quantity} onChange={(e) => update("quantity", e.target.value)} />
            </label>
            <label>Type
              <select value={form.order_type} onChange={(e) => update("order_type", e.target.value)}>
                <option value="MARKET">MARKET</option>
                <option value="LIMIT">LIMIT</option>
              </select>
            </label>
            {form.order_type === "LIMIT" && (
              <label>Limit price
                <input type="number" step="0.05" value={form.limit_price} onChange={(e) => update("limit_price", e.target.value)} />
              </label>
            )}
            <label>Product
              <select value={form.product} onChange={(e) => update("product", e.target.value)}>
                <option value="MIS">MIS (intraday)</option>
                <option value="CNC">CNC (delivery)</option>
                <option value="NRML">NRML</option>
              </select>
            </label>
          </div>
          <div className="form-actions">
            <button className={`btn ${form.side === "BUY" ? "btn-buy" : "btn-sell"}`} disabled={busy}>
              {busy ? "Placing…" : `Place ${form.side} order`}
            </button>
          </div>
        </form>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Order book</h2>
          <span className="muted" style={{ fontSize: 12 }}>{orders.length} orders</span>
        </div>
        {orders.length === 0 ? (
          <p className="muted">No orders yet.</p>
        ) : (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>#</th><th>Symbol</th><th>Side</th>
                  <th className="num">Filled/Qty</th><th>Type</th>
                  <th className="num">Avg</th><th>Status</th><th>Broker</th><th></th>
                </tr>
              </thead>
              <tbody>
                {orders.map((o) => (
                  <tr key={o.id}>
                    <td className="muted">{o.id}</td>
                    <td style={{ fontWeight: 600 }}>{o.symbol}</td>
                    <td><span className={`badge badge-${o.side.toLowerCase()}`}>{o.side}</span></td>
                    <td className="num">{o.filled_quantity}/{o.quantity}</td>
                    <td>{o.order_type}</td>
                    <td className="num">{o.average_price ?? "—"}</td>
                    <td><span className={`badge ${statusBadge(o.status)}`} title={o.status_message}>{o.status}</span></td>
                    <td className="muted">{o.provider}</td>
                    <td>
                      {["PENDING", "SUBMITTED", "PARTIAL"].includes(o.status) && (
                        <button className="btn btn-small btn-danger" onClick={() => cancel(o.id)}>Cancel</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
