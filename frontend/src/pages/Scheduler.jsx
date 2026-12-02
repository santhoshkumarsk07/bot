import { useEffect, useState } from "react";
import { api } from "../api.js";
import { inr } from "../format.js";

const WD = ["Mon", "Tue", "Wed", "Thu", "Fri"];
const LEVEL_BADGE = { success: "badge-live", info: "badge-paper", warn: "badge-synthetic", error: "badge-rejected" };

export default function Scheduler() {
  const [status, setStatus] = useState(null);
  const [variants, setVariants] = useState([]);
  const [notes, setNotes] = useState([]);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      const [s, v, n] = await Promise.all([
        api("/api/options/scheduler/status"),
        api("/api/options/variants"),
        api("/api/options/notifications?limit=40"),
      ]);
      setStatus(s);
      setVariants(v);
      setNotes(n);
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);

  async function toggle(v) {
    setError("");
    try {
      await api(`/api/options/variants/${v.id}/status?running=${v.status !== "running"}`, { method: "POST" });
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  async function runNow() {
    setBusy(true);
    setMsg("");
    setError("");
    try {
      const r = await api("/api/options/scheduler/run-now", { method: "POST" });
      setMsg(`Ran ${r.variants_run} variants for ${r.day} · booked ${inr(r.booked_pnl)}`);
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function squareOff() {
    setBusy(true);
    try {
      const r = await api("/api/options/scheduler/square-off", { method: "POST" });
      setMsg(`Squared off ${r.closed} open positions`);
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (!status) return <div className="muted">Loading…</div>;

  return (
    <div className="rise">
      <div className="page-head">
        <h1>Scheduler</h1>
        <p>Automated intraday runs, Dhan auto-login, square-off and alerts.</p>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert alert-info">{msg}</div>}

      <div className="dash-grid" style={{ gridTemplateColumns: "1fr 340px" }}>
        <div>
          <section className="panel">
            <div className="panel-head">
              <h2>Automation</h2>
              <span className={`badge ${status.enabled ? "badge-live" : "badge-closed"}`}>
                {status.enabled ? "SCHEDULER ON" : "SCHEDULER OFF"}
              </span>
            </div>
            <div className="tile-row" style={{ gridTemplateColumns: "repeat(4,1fr)" }}>
              <div className="tile"><div className="tile-label">Dhan login</div><div className="tile-value" style={{ fontSize: 18 }}>{status.login_time}</div></div>
              <div className="tile"><div className="tile-label">Tick</div><div className="tile-value" style={{ fontSize: 18 }}>{status.tick_seconds}s</div></div>
              <div className="tile"><div className="tile-label">Square-off</div><div className="tile-value" style={{ fontSize: 18 }}>{status.square_off_time}</div></div>
              <div className="tile"><div className="tile-label">Telegram</div><div className="tile-value" style={{ fontSize: 18 }}>{status.telegram_configured ? "ON" : "—"}</div></div>
            </div>
            <div className="form-actions">
              <button className="btn btn-primary" disabled={busy} onClick={runNow}>{busy ? "Running…" : "Run now (simulate today)"}</button>
              <button className="btn btn-danger" disabled={busy} onClick={squareOff}>Square off</button>
            </div>
            <p className="hint" style={{ marginTop: 12 }}>{status.note}</p>
          </section>

          <section className="panel">
            <div className="panel-head"><h2>Weekday schedule</h2></div>
            <table className="table">
              <thead>
                <tr><th>Variant</th><th>Index</th><th>Mode</th>{WD.map((d) => <th key={d} className="num">{d}</th>)}<th></th></tr>
              </thead>
              <tbody>
                {variants.map((v) => (
                  <tr key={v.id}>
                    <td style={{ fontWeight: 600 }}>{v.name}</td>
                    <td>{v.index}</td>
                    <td><span className={`badge badge-${v.mode}`}>{v.mode}</span></td>
                    {WD.map((d, i) => (
                      <td key={d} className="num">
                        {(v.run_weekdays || []).includes(i)
                          ? <span style={{ color: "var(--profit)" }}>●</span>
                          : <span className="muted">·</span>}
                      </td>
                    ))}
                    <td>
                      <button className={`btn btn-small ${v.status === "running" ? "btn-danger" : "btn-primary"}`} onClick={() => toggle(v)}>
                        {v.status === "running" ? "Stop" : "Start"}
                      </button>
                    </td>
                  </tr>
                ))}
                {variants.length === 0 && <tr><td colSpan="8" className="muted">No variants yet.</td></tr>}
              </tbody>
            </table>
          </section>
        </div>

        <section className="panel">
          <div className="panel-head"><h2>Alerts feed</h2><span className="muted" style={{ fontSize: 11 }}>Telegram mirror</span></div>
          <div style={{ maxHeight: "70vh", overflow: "auto" }}>
            {notes.length === 0 ? <p className="muted">No alerts yet. Run the scheduler to generate activity.</p> : notes.map((n) => (
              <div key={n.id} className="pos-row" style={{ alignItems: "flex-start" }}>
                <span className={`badge ${LEVEL_BADGE[n.level] || "badge-paper"}`} style={{ marginTop: 2 }}>{n.category}</span>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 13, fontWeight: 500 }}>{n.title}</div>
                  {n.body && <div className="muted" style={{ fontSize: 11 }}>{n.body}</div>}
                  <div className="muted" style={{ fontSize: 10 }}>
                    {new Date(n.created_at).toLocaleTimeString()} · {n.simulated ? "simulated" : "sent"}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
