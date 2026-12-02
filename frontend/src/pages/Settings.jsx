import { useEffect, useState } from "react";
import { api } from "../api.js";

function StatusDot({ on }) {
  return <span style={{ width: 9, height: 9, borderRadius: "50%", display: "inline-block",
    background: on ? "var(--profit)" : "var(--text-lo)", marginRight: 7 }} />;
}

export default function Settings() {
  const [s, setS] = useState(null);
  const [error, setError] = useState("");
  const [newHol, setNewHol] = useState({ date: "", name: "" });
  const [busy, setBusy] = useState(false);

  async function load() {
    try { setS(await api("/api/options/settings")); } catch (e) { setError(e.message); }
  }
  useEffect(() => { load(); }, []);

  const editable = s?.editable;

  async function act(fn) {
    setBusy(true); setError("");
    try { await fn(); await load(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const addHoliday = () => act(async () => {
    if (!newHol.date) throw new Error("Pick a date.");
    await api("/api/options/settings/holidays/custom", { method: "POST", body: newHol });
    setNewHol({ date: "", name: "" });
  });
  const removeCustom = (d) => act(() => api(`/api/options/settings/holidays/custom/${d}`, { method: "DELETE" }));
  const toggleBaseline = (d, active) => act(() => api("/api/options/settings/holidays/baseline/toggle", { method: "POST", body: { date: d, active } }));
  const setExpiry = (ix, wd) => act(() => api("/api/options/settings/expiry", { method: "PUT", body: { [ix]: Number(wd) } }));

  if (error && !s) return <div className="alert alert-error">{error}</div>;
  if (!s) return <div className="muted">Loading settings…</div>;

  const activeCount = s.holidays.filter((h) => h.active).length;
  const tradingDays = s.weekday_names.slice(0, 5);

  return (
    <div className="rise">
      <div className="page-head"><h1>Settings</h1>
        <p>Trading calendar, expiry days, charges and integrations. {editable ? "You're an admin — changes apply immediately." : "Read-only (admin role required to edit)."}</p>
      </div>
      {error && <div className="alert alert-error">{error}</div>}

      {/* Expiry + market hours */}
      <section className="panel">
        <div className="panel-head"><h2>Expiry & hours</h2></div>
        <div className="form-grid">
          {["NIFTY", "SENSEX"].map((ix) => (
            <label key={ix}>{ix} weekly expiry
              <select value={s.expiry_weekday[ix]} disabled={!editable || busy} onChange={(e) => setExpiry(ix, e.target.value)}>
                {tradingDays.map((d, i) => <option key={i} value={i}>{d}</option>)}
              </select>
            </label>
          ))}
          <label>Market hours
            <input value={`${s.market_hours.open} – ${s.market_hours.close} IST`} disabled readOnly />
          </label>
        </div>
        <p className="hint" style={{ marginTop: 6 }}>When an expiry lands on a holiday it rolls back to the previous trading day automatically.</p>
      </section>

      {/* Holiday calendar */}
      <section className="panel">
        <div className="panel-head"><h2>Trading holidays</h2>
          <span className="panel-sub" style={{ margin: 0 }}>{activeCount} active · NSE & BSE share one calendar</span>
        </div>
        {editable && (
          <div className="form-grid" style={{ gridTemplateColumns: "180px 1fr auto", alignItems: "end", marginBottom: 12 }}>
            <label>Add date
              <input type="date" value={newHol.date} onChange={(e) => setNewHol((h) => ({ ...h, date: e.target.value }))} />
            </label>
            <label>Name
              <input placeholder="e.g. Special holiday" value={newHol.name} onChange={(e) => setNewHol((h) => ({ ...h, name: e.target.value }))} />
            </label>
            <button className="btn btn-primary" disabled={busy} onClick={addHoliday}>Add</button>
          </div>
        )}
        <div className="table-scroll" style={{ maxHeight: 360 }}>
          <table className="table">
            <thead><tr><th>Date</th><th>Holiday</th><th>Source</th><th></th></tr></thead>
            <tbody>
              {s.holidays.map((h) => (
                <tr key={`${h.source}-${h.date}`} style={{ opacity: h.active ? 1 : 0.45 }}>
                  <td style={{ fontFamily: "var(--font-mono)" }}>{h.date}</td>
                  <td>{h.name}</td>
                  <td><span className={`badge ${h.source === "custom" ? "badge-paper" : "badge-closed"}`}>{h.source}</span></td>
                  <td className="num">
                    {editable && (h.source === "custom"
                      ? <button className="btn btn-small" onClick={() => removeCustom(h.date)} disabled={busy}>Remove</button>
                      : <button className="btn btn-small" onClick={() => toggleBaseline(h.date, !h.active)} disabled={busy}>{h.active ? "Disable" : "Enable"}</button>)}
                    {!h.active && <span className="muted" style={{ fontSize: 11, marginLeft: 8 }}>off</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Integrations */}
      <section className="panel">
        <div className="panel-head"><h2>Integrations</h2><span className="panel-sub" style={{ margin: 0 }}>Secrets live in backend/.env — never editable here</span></div>
        <div className="dash-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))" }}>
          <div className="tile" style={{ alignItems: "flex-start" }}>
            <div className="tile-label">Dhan broker</div>
            <div style={{ fontSize: 13, marginTop: 4 }}><StatusDot on={s.integrations.dhan.configured} />{s.integrations.dhan.configured ? "Credentials present" : "Not connected"}</div>
            <div style={{ fontSize: 13 }}><StatusDot on={s.integrations.dhan.allow_live_trading} />Live trading {s.integrations.dhan.allow_live_trading ? "ARMED" : "off (safe)"}</div>
            <div className="tile-sub">Auto-login {s.integrations.dhan.login_time} · set DHAN keys + ALLOW_LIVE_TRADING in .env</div>
          </div>
          <div className="tile" style={{ alignItems: "flex-start" }}>
            <div className="tile-label">Telegram alerts</div>
            <div style={{ fontSize: 13, marginTop: 4 }}><StatusDot on={s.integrations.telegram.configured} />{s.integrations.telegram.configured ? "Connected" : "Recorded in-app only"}</div>
            <div className="tile-sub">Set TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID in .env to deliver alerts.</div>
          </div>
          <div className="tile" style={{ alignItems: "flex-start" }}>
            <div className="tile-label">AI Analyst</div>
            <div style={{ fontSize: 13, marginTop: 4 }}><StatusDot on={s.integrations.ai.enabled} />{s.integrations.ai.enabled ? `Claude · ${s.integrations.ai.model}` : "Local analyst"}</div>
            <div className="tile-sub">{s.integrations.ai.note}</div>
          </div>
        </div>
      </section>

      {/* Charges */}
      <section className="panel">
        <div className="panel-head"><h2>Charge schedule</h2><span className="panel-sub" style={{ margin: 0 }}>Applied to every P&L — verify against your broker's contract note</span></div>
        <table className="table">
          <tbody>
            {[
              ["Brokerage", `₹${s.charges.brokerage_per_order} per order`],
              ["STT (sell premium)", `${s.charges.stt_sell_pct}%`],
              ["Exchange txn — NSE / BSE", `${s.charges.exchange_txn_pct_nse}% / ${s.charges.exchange_txn_pct_bse}%`],
              ["SEBI turnover fee", `${s.charges.sebi_fee_pct}%`],
              ["Stamp duty (buy)", `${s.charges.stamp_duty_buy_pct}%`],
              ["GST", `${s.charges.gst_pct}%`],
            ].map(([k, v]) => (
              <tr key={k}><td>{k}</td><td className="num">{v}</td></tr>
            ))}
          </tbody>
        </table>
      </section>

      {/* Scheduler */}
      <section className="panel">
        <div className="panel-head"><h2>Scheduler</h2></div>
        <div style={{ fontSize: 13 }}>
          <StatusDot on={s.scheduler.enabled} />{s.scheduler.enabled ? "Enabled" : "Disabled"} · tick {s.scheduler.tick_seconds}s · square-off {s.scheduler.square_off_time}
        </div>
        <p className="hint" style={{ marginTop: 8 }}>Toggle with OPTIONS_SCHEDULER_ENABLED in .env. When on, running variants are evaluated intraday and squared off automatically.</p>
      </section>
    </div>
  );
}
