import { useEffect, useState } from "react";
import { api } from "../api.js";

function Light({ ok }) {
  return <span style={{ width: 11, height: 11, borderRadius: "50%", flexShrink: 0,
    background: ok ? "var(--profit)" : "var(--loss)",
    boxShadow: `0 0 10px ${ok ? "var(--profit-glow)" : "var(--loss-glow)"}` }} />;
}

export default function LiveControl() {
  const [st, setSt] = useState(null);
  const [variants, setVariants] = useState([]);
  const [dhan, setDhan] = useState({ client_id: "", access_token: "" });
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      const [s, v] = await Promise.all([api("/api/options/live/status"), api("/api/options/variants")]);
      setSt(s); setVariants(v);
    } catch (e) { setError(e.message); }
  }
  useEffect(() => { load(); }, []);

  async function act(fn, ok) {
    setBusy(true); setError(""); setMsg("");
    try { await fn(); if (ok) setMsg(ok); await load(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const connect = () => act(async () => {
    if (!dhan.client_id || !dhan.access_token) throw new Error("Enter client id and access token.");
    await api("/api/options/live/dhan/connect", { method: "POST", body: dhan });
    setDhan({ client_id: "", access_token: "" });
  }, "Dhan credentials saved (encrypted).");
  const routing = (on) => act(() => api("/api/options/live/dhan/routing", { method: "POST", body: { on } }), `Live routing ${on ? "enabled" : "disabled"}.`);
  const kill = (on) => act(() => api("/api/options/live/kill", { method: "POST", body: { on } }), on ? "Kill switch ON — all live disarmed." : "Kill switch off.");
  const arm = (id, live) => act(() => api(`/api/options/live/variants/${id}/arm`, { method: "POST", body: { live } }), live ? "Strategy armed LIVE (1 lot)." : "Strategy back to paper.");

  if (error && !st) return <div className="alert alert-error">{error}</div>;
  if (!st) return <div className="muted">Loading live control…</div>;

  const live = st.can_trade_live;
  return (
    <div className="rise">
      <div className="page-head" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div><h1>Live Control</h1><p>Everything here is gated and off by default. The platform stays in paper mode until every check is green and you arm a strategy at 1 lot. Nothing goes live on its own.</p></div>
        <span className={`badge ${live ? "badge-live" : "badge-paper"}`} style={{ fontSize: 13, padding: "6px 12px" }}>{live ? "LIVE ARMED-READY" : "PAPER"}</span>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert" style={{ borderColor: "var(--brand)" }}>{msg}</div>}

      {/* Kill switch */}
      <section className="panel" style={{ borderColor: st.kill_switch ? "var(--loss)" : "var(--border)" }}>
        <div className="panel-head" style={{ alignItems: "center" }}>
          <div><h2 style={{ margin: 0 }}>Kill switch</h2>
            <span className="panel-sub" style={{ display: "block", margin: "3px 0 0" }}>Blocks every order instantly and disarms all live strategies.</span>
          </div>
          <button className="btn" disabled={busy} onClick={() => kill(!st.kill_switch)}
            style={{ background: st.kill_switch ? "var(--loss)" : "transparent",
                     borderColor: "var(--loss)", color: st.kill_switch ? "#fff" : "var(--loss)",
                     fontWeight: 800, minWidth: 150 }}>
            {st.kill_switch ? "◉ ENGAGED — release" : "Engage kill switch"}
          </button>
        </div>
      </section>

      {/* Preflight */}
      <section className="panel">
        <div className="panel-head"><h2>Pre-live checklist</h2>
          <span className={`badge ${st.can_trade_live ? "badge-live" : "badge-closed"}`}>{st.can_trade_live ? "all systems go" : "not live-ready"}</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {st.checks.map((c) => (
            <div key={c.key} style={{ display: "flex", gap: 12, alignItems: "center" }}>
              <Light ok={c.ok} />
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 13.5, fontWeight: 600 }}>{c.label}</div>
                {!c.ok && <div className="muted" style={{ fontSize: 12 }}>{c.hint}</div>}
              </div>
            </div>
          ))}
        </div>
        <p className="hint" style={{ marginTop: 12 }}>{st.paper_note}</p>
      </section>

      <div className="dash-grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
        {/* Dhan connect */}
        <section className="panel">
          <div className="panel-head"><h2>Dhan broker</h2>
            {st.dhan.connected
              ? <span className="badge badge-live">{st.dhan.client_id} · {st.dhan.live_enabled ? "routing ON" : "routing off"}</span>
              : <span className="badge badge-closed">not connected</span>}
          </div>
          <label>Client ID
            <input value={dhan.client_id} onChange={(e) => setDhan((d) => ({ ...d, client_id: e.target.value }))} placeholder="Dhan client id" />
          </label>
          <label>Access token
            <input type="password" value={dhan.access_token} onChange={(e) => setDhan((d) => ({ ...d, access_token: e.target.value }))} placeholder="pasted once, stored encrypted" />
          </label>
          <div className="form-actions" style={{ marginTop: 10, gap: 8, display: "flex" }}>
            <button className="btn btn-primary" disabled={busy} onClick={connect}>{st.dhan.connected ? "Update credentials" : "Connect Dhan"}</button>
            {st.dhan.connected && (
              <button className="btn" disabled={busy} onClick={() => routing(!st.dhan.live_enabled)}>
                {st.dhan.live_enabled ? "Disable live routing" : "Enable live routing"}
              </button>
            )}
          </div>
          <p className="hint" style={{ marginTop: 8 }}>Credentials are Fernet-encrypted in the DB, never in the frontend bundle or git. Connecting does not enable live — routing and arming are separate, deliberate steps.</p>
        </section>

        {/* Arm strategies */}
        <section className="panel">
          <div className="panel-head"><h2>Arm strategies</h2><span className="panel-sub" style={{ margin: 0 }}>live is capped at {st.live_lot_cap} lot</span></div>
          {variants.length === 0 ? <p className="muted">No strategies yet.</p> : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {variants.map((v) => {
                const isLive = v.mode === "live";
                const blocked = !st.can_arm || v.lots > st.live_lot_cap;
                return (
                  <div key={v.id} style={{ display: "flex", alignItems: "center", gap: 10,
                    border: "1px solid var(--border)", borderRadius: 10, padding: "9px 12px" }}>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontWeight: 600, fontSize: 13 }}>{v.name}</div>
                      <div className="muted" style={{ fontSize: 11 }}>{v.index} · {v.lots} lot{v.lots !== 1 ? "s" : ""}</div>
                    </div>
                    <span className={`badge ${isLive ? "badge-live" : "badge-paper"}`}>{isLive ? "LIVE" : "PAPER"}</span>
                    <button className="btn btn-small" disabled={busy || (!isLive && blocked)}
                      onClick={() => arm(v.id, !isLive)} title={!isLive && blocked ? (v.lots > st.live_lot_cap ? "Set to 1 lot to arm" : "Checklist not all green") : ""}>
                      {isLive ? "Disarm" : "Arm live"}
                    </button>
                  </div>
                );
              })}
            </div>
          )}
          {!st.can_arm && <p className="hint" style={{ marginTop: 8 }}>Arming is disabled until the master switch is on, Dhan is connected, and the kill switch is off.</p>}
        </section>
      </div>
    </div>
  );
}
