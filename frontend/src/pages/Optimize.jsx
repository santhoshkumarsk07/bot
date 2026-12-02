import { useState } from "react";
import { api } from "../api.js";
import { useCatalog } from "../useCatalog.js";

export default function Optimize() {
  const { catalog, byKey } = useCatalog();
  const [form, setForm] = useState({
    symbol: "NIFTY", strategy_type: "sma_crossover", metric: "sharpe",
    days: 730, use_split: true, train_fraction: 0.7,
    quantity: 50, capital: 200000, stop_loss_pct: 2, take_profit_pct: 4,
    commission_pct: 0.03, slippage_pct: 0.05, top_n: 10,
  });
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const spec = byKey[form.strategy_type];

  function update(key, value) {
    const numericKeys = new Set([
      "days", "train_fraction", "quantity", "capital",
      "stop_loss_pct", "take_profit_pct", "commission_pct", "slippage_pct", "top_n",
    ]);
    setForm((f) => ({ ...f, [key]: numericKeys.has(key) ? Number(value) : value }));
  }

  async function run(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    setResult(null);
    try {
      setResult(await api("/api/optimize", { method: "POST", body: form }));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="page-head">
        <h1>Optimize</h1>
        <p>Grid-search a strategy's parameters on real data. With a train/test split, each result is re-scored on unseen data to expose overfitting.</p>
      </div>

      <section className="panel">
        <div className="panel-head"><h2>Search setup</h2></div>
        {error && <div className="alert alert-error">{error}</div>}
        <form onSubmit={run}>
          <div className="form-grid">
            <label>Symbol
              <input value={form.symbol} onChange={(e) => update("symbol", e.target.value.toUpperCase())} required />
            </label>
            <label>Strategy
              <select value={form.strategy_type} onChange={(e) => update("strategy_type", e.target.value)}>
                {catalog.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
              </select>
            </label>
            <label>Rank by
              <select value={form.metric} onChange={(e) => update("metric", e.target.value)}>
                <option value="sharpe">Sharpe ratio</option>
                <option value="total_return">Total return</option>
                <option value="profit_factor">Profit factor</option>
              </select>
            </label>
            <label>History (days)
              <input type="number" min="60" max="2000" value={form.days} onChange={(e) => update("days", e.target.value)} />
            </label>
            <label>Train fraction
              <input type="number" step="0.05" min="0.3" max="0.9" value={form.train_fraction} onChange={(e) => update("train_fraction", e.target.value)} />
            </label>
            <label>Quantity
              <input type="number" min="1" value={form.quantity} onChange={(e) => update("quantity", e.target.value)} />
            </label>
            <label>Capital (₹)
              <input type="number" min="1" value={form.capital} onChange={(e) => update("capital", e.target.value)} />
            </label>
            <label>Top results
              <input type="number" min="1" max="50" value={form.top_n} onChange={(e) => update("top_n", e.target.value)} />
            </label>
          </div>
          {spec && <div className="strategy-desc">{spec.description}</div>}
          <label style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
            <input type="checkbox" checked={form.use_split} onChange={(e) => setForm((f) => ({ ...f, use_split: e.target.checked }))} style={{ width: "auto" }} />
            Use out-of-sample train/test split
          </label>
          <div className="form-actions">
            <button className="btn btn-primary" disabled={busy}>{busy ? "Optimizing…" : "Run optimization"}</button>
            {busy && <span className="spinner">Testing parameter combinations on real data…</span>}
          </div>
        </form>
      </section>

      {result && (
        <section className="panel">
          <div className="panel-head">
            <h2>Results</h2>
            <span className="muted" style={{ fontSize: 12 }}>
              {result.resolved_symbol} · {result.combinations_tested} tested · ranked by {result.metric}
            </span>
          </div>
          <div className="alert alert-info">
            Best parameters:{" "}
            <strong className="mono">
              {Object.entries(result.best_params).map(([k, v]) => `${k}=${v}`).join(", ")}
            </strong>
          </div>
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>#</th><th>Params</th>
                  <th className="num">Train ret</th><th className="num">Train Sharpe</th><th className="num">Trades</th>
                  {result.use_split && <th className="num">Test ret</th>}
                  {result.use_split && <th className="num">Test Sharpe</th>}
                </tr>
              </thead>
              <tbody>
                {result.trials.map((t, i) => (
                  <tr key={i}>
                    <td className="muted">{i + 1}</td>
                    <td className="mono" style={{ fontSize: 12 }}>{Object.entries(t.params).map(([k, v]) => `${k}=${v}`).join(", ")}</td>
                    <td className={`num ${t.train_return_pct >= 0 ? "pos" : "neg"}`}>{t.train_return_pct}%</td>
                    <td className="num">{t.train_sharpe}</td>
                    <td className="num">{t.train_trades}</td>
                    {result.use_split && <td className={`num ${(t.test_return_pct ?? 0) >= 0 ? "pos" : "neg"}`}>{t.test_return_pct}%</td>}
                    {result.use_split && <td className="num">{t.test_sharpe}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {result.use_split && (
            <p className="hint">Strong in training but weak in test = overfit. Prefer params that hold up out of sample.</p>
          )}
        </section>
      )}
    </div>
  );
}
