import { useEffect, useState } from "react";
import { api } from "../api.js";

export default function RiskAudit() {
  const [risk, setRisk] = useState(null);
  const [audit, setAudit] = useState([]);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      const [r, a] = await Promise.all([api("/api/risk"), api("/api/audit?limit=100")]);
      setRisk(r);
      setAudit(a);
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);

  const update = (k, v) => setRisk((r) => ({ ...r, [k]: v }));

  async function save(e) {
    e.preventDefault();
    setError("");
    setMsg("");
    setBusy(true);
    try {
      await api("/api/risk", {
        method: "PUT",
        body: {
          kill_switch: risk.kill_switch,
          max_open_positions: Number(risk.max_open_positions),
          max_order_value: Number(risk.max_order_value),
          max_daily_loss: Number(risk.max_daily_loss),
          max_symbol_exposure: Number(risk.max_symbol_exposure),
        },
      });
      setMsg("Risk limits saved.");
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggleKill() {
    setError("");
    try {
      await api(`/api/risk/kill-switch?on=${!risk.kill_switch}`, { method: "POST" });
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  if (!risk) return <div className="muted">Loading…</div>;

  return (
    <div>
      <div className="page-head">
        <h1>Risk &amp; Audit</h1>
        <p>Pre-trade limits enforced on every order by the OMS, plus a log of significant actions.</p>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert alert-info">{msg}</div>}

      <section className="panel" style={risk.kill_switch ? { borderColor: "var(--down)" } : {}}>
        <div className="panel-head">
          <div>
            <h2>Kill switch</h2>
            <p className="panel-sub" style={{ margin: "4px 0 0" }}>When on, all new orders are blocked immediately.</p>
          </div>
          <button className={`btn ${risk.kill_switch ? "btn-danger" : "btn-primary"}`} onClick={toggleKill}>
            {risk.kill_switch ? "● Kill switch ON — release" : "Activate kill switch"}
          </button>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head"><h2>Risk limits</h2></div>
        <form onSubmit={save}>
          <div className="form-grid">
            <label>Max open positions
              <input type="number" min="1" value={risk.max_open_positions} onChange={(e) => update("max_open_positions", e.target.value)} />
            </label>
            <label>Max order value (₹)
              <input type="number" min="1" value={risk.max_order_value} onChange={(e) => update("max_order_value", e.target.value)} />
            </label>
            <label>Max daily loss (₹)
              <input type="number" min="1" value={risk.max_daily_loss} onChange={(e) => update("max_daily_loss", e.target.value)} />
            </label>
            <label>Max symbol exposure (₹)
              <input type="number" min="1" value={risk.max_symbol_exposure} onChange={(e) => update("max_symbol_exposure", e.target.value)} />
            </label>
          </div>
          <div className="form-actions">
            <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save limits"}</button>
          </div>
        </form>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Audit trail</h2>
          <span className="muted" style={{ fontSize: 12 }}>{audit.length} entries</span>
        </div>
        {audit.length === 0 ? (
          <p className="muted">No audit entries yet.</p>
        ) : (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr><th>Time</th><th>Category</th><th>Action</th><th>Detail</th></tr>
              </thead>
              <tbody>
                {audit.map((a) => (
                  <tr key={a.id}>
                    <td className="mono muted" style={{ fontSize: 12 }}>{new Date(a.created_at).toLocaleString()}</td>
                    <td><span className="badge badge-paper">{a.category}</span></td>
                    <td style={{ fontWeight: 500 }}>{a.action}</td>
                    <td className="muted mono" style={{ fontSize: 12 }}>
                      {Object.entries(a.detail)
                        .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`)
                        .join("  ")}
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
