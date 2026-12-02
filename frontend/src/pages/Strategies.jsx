import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useCatalog } from "../useCatalog.js";
import StrategyParams, { defaultParams } from "../components/StrategyParams.jsx";

const BASE = {
  name: "", symbol: "", strategy_type: "sma_crossover", params: {},
  quantity: 1, capital: 100000, stop_loss_pct: 2, take_profit_pct: 4,
  status: "paper", notes: "",
};
const NUMERIC = new Set(["quantity", "capital", "stop_loss_pct", "take_profit_pct"]);

export default function Strategies() {
  const { catalog, byKey } = useCatalog();
  const [items, setItems] = useState([]);
  const [form, setForm] = useState(BASE);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setItems(await api("/api/strategies"));
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (catalog.length && !editingId && Object.keys(form.params).length === 0) {
      setForm((f) => ({ ...f, params: defaultParams(byKey[f.strategy_type]) }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalog]);

  const spec = byKey[form.strategy_type];
  const update = (k, v) => setForm((f) => ({ ...f, [k]: NUMERIC.has(k) ? Number(v) : v }));
  const updateParam = (k, v) => setForm((f) => ({ ...f, params: { ...f.params, [k]: v } }));
  const changeType = (t) => setForm((f) => ({ ...f, strategy_type: t, params: defaultParams(byKey[t]) }));

  function startEdit(s) {
    setEditingId(s.id);
    setForm({ ...BASE, ...s, params: { ...s.params } });
    setError("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  function resetForm() {
    setEditingId(null);
    setForm({ ...BASE, params: defaultParams(byKey["sma_crossover"]) });
    setError("");
  }

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (editingId) await api(`/api/strategies/${editingId}`, { method: "PUT", body: form });
      else await api("/api/strategies", { method: "POST", body: form });
      resetForm();
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(id) {
    if (!confirm("Delete this strategy?")) return;
    try {
      await api(`/api/strategies/${id}`, { method: "DELETE" });
      if (editingId === id) resetForm();
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div>
      <div className="page-head">
        <h1>Strategies</h1>
        <p>Configure strategies from the library and set position size and risk limits.</p>
      </div>

      <section className="panel">
        <div className="panel-head"><h2>{editingId ? "Edit strategy" : "New strategy"}</h2></div>
        {error && <div className="alert alert-error">{error}</div>}
        <form onSubmit={submit}>
          <div className="form-grid">
            <label>Name
              <input value={form.name} onChange={(e) => update("name", e.target.value)} required />
            </label>
            <label>Symbol
              <input value={form.symbol} onChange={(e) => update("symbol", e.target.value.toUpperCase())} placeholder="NIFTY, RELIANCE.NS, AAPL" required />
            </label>
            <label>Strategy
              <select value={form.strategy_type} onChange={(e) => changeType(e.target.value)}>
                {catalog.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
              </select>
            </label>
            <label>Status
              <select value={form.status} onChange={(e) => update("status", e.target.value)}>
                <option value="paper">Paper</option>
                <option value="live">Live</option>
                <option value="stopped">Stopped</option>
              </select>
            </label>
          </div>

          {spec && <div className="strategy-desc">{spec.description}</div>}

          <div className="form-grid">
            <StrategyParams spec={spec} values={form.params} onChange={updateParam} />
            <label>Quantity
              <input type="number" min="1" value={form.quantity} onChange={(e) => update("quantity", e.target.value)} />
            </label>
            <label>Capital (₹)
              <input type="number" min="1" value={form.capital} onChange={(e) => update("capital", e.target.value)} />
            </label>
            <label>Stop loss %
              <input type="number" step="0.1" min="0" value={form.stop_loss_pct} onChange={(e) => update("stop_loss_pct", e.target.value)} />
            </label>
            <label>Take profit %
              <input type="number" step="0.1" min="0" value={form.take_profit_pct} onChange={(e) => update("take_profit_pct", e.target.value)} />
            </label>
            <label className="full">Notes
              <textarea rows="2" value={form.notes} onChange={(e) => update("notes", e.target.value)} />
            </label>
          </div>

          <div className="form-actions">
            <button className="btn btn-primary" disabled={busy}>{editingId ? "Save changes" : "Create strategy"}</button>
            {editingId && <button type="button" className="btn btn-ghost" onClick={resetForm}>Cancel</button>}
          </div>
        </form>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Your strategies</h2>
          <span className="muted" style={{ fontSize: 12 }}>{items.length} total</span>
        </div>
        {items.length === 0 ? (
          <p className="muted">No strategies yet. Create one above.</p>
        ) : (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th><th>Symbol</th><th>Strategy</th><th>Params</th>
                  <th className="num">Qty</th><th className="num">SL / TP</th><th>Status</th><th></th>
                </tr>
              </thead>
              <tbody>
                {items.map((s) => (
                  <tr key={s.id}>
                    <td style={{ fontWeight: 600 }}>{s.name}</td>
                    <td>{s.symbol}</td>
                    <td>{byKey[s.strategy_type]?.label || s.strategy_type}</td>
                    <td className="muted mono" style={{ fontSize: 12 }}>
                      {Object.entries(s.params).map(([k, v]) => `${k}=${v}`).join(", ")}
                    </td>
                    <td className="num">{s.quantity}</td>
                    <td className="num">{s.stop_loss_pct}% / {s.take_profit_pct}%</td>
                    <td><span className={`badge badge-${s.status}`}>{s.status}</span></td>
                    <td className="row-actions">
                      <button className="btn btn-small" onClick={() => startEdit(s)}>Edit</button>
                      <button className="btn btn-small btn-danger" onClick={() => remove(s.id)}>Delete</button>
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
