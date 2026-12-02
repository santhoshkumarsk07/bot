import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { inr, inrCompact } from "../format.js";
import LineChart from "../components/LineChart.jsx";

const TABS = ["Overview", "Trades", "Parameters", "Logs"];

function Stat({ label, value, tone }) {
  return (
    <div className="tile"><div className="tile-label">{label}</div>
      <div className={`tile-value ${tone || ""}`} style={{ fontSize: 20 }}>{value}</div></div>
  );
}

// Premium chart with entry/exit markers + target/stop level lines.
function PremiumChart({ data }) {
  if (!data) return null;
  const prem = data.series.map((s, i) => ({ x: i, y: s.premium }));
  const w = 760, h = 240, pad = { l: 8, r: 54, t: 12, b: 20 };
  const ys = data.series.map((s) => s.premium).concat([data.target, data.stop]);
  const min = Math.min(...ys), max = Math.max(...ys);
  const X = (i) => pad.l + (i / (data.series.length - 1)) * (w - pad.l - pad.r);
  const Y = (v) => pad.t + (h - pad.t - pad.b) - ((v - min) / (max - min || 1)) * (h - pad.t - pad.b);
  const line = data.series.map((s, i) => `${i ? "L" : "M"} ${X(i).toFixed(1)} ${Y(s.premium).toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="chart">
      {[data.target, data.stop].map((lvl, k) => (
        <g key={k}>
          <line x1={pad.l} x2={w - pad.r} y1={Y(lvl)} y2={Y(lvl)} stroke={k === 0 ? "var(--profit)" : "var(--loss)"} strokeDasharray="4 4" strokeWidth="1" />
          <text x={w - pad.r + 4} y={Y(lvl) + 3} className="axis-label" style={{ fill: k === 0 ? "var(--profit)" : "var(--loss)" }}>{Math.round(lvl)}</text>
        </g>
      ))}
      <path d={line} fill="none" stroke="var(--brand-2)" strokeWidth="1.8" />
      {data.entry_idx != null && <circle cx={X(data.entry_idx)} cy={Y(data.series[data.entry_idx].premium)} r="5" className="marker-buy" />}
      {data.exit_idx != null && <circle cx={X(data.exit_idx)} cy={Y(data.series[data.exit_idx].premium)} r="5" className="marker-sell" />}
    </svg>
  );
}

export default function VariantDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const [sum, setSum] = useState(null);
  const [trades, setTrades] = useState([]);
  const [tab, setTab] = useState("Overview");
  const [sel, setSel] = useState(null);
  const [prem, setPrem] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api(`/api/options/variants/${id}/summary`).then(setSum).catch((e) => setError(e.message));
    api(`/api/options/variants/${id}/trades?limit=500`).then(setTrades).catch(() => {});
  }, [id]);

  async function openTrade(t) {
    setSel(t);
    setPrem(null);
    try {
      setPrem(await api(`/api/options/trades/${t.id}/premium`));
    } catch (e) {
      setError(e.message);
    }
  }

  if (error) return <div className="alert alert-error">{error}</div>;
  if (!sum) return <div className="muted">Loading…</div>;

  const curve = sum.equity_curve.map((p, i) => ({ x: i, y: p.equity }));
  const up = sum.booked >= 0;

  return (
    <div className="rise">
      <div className="page-head" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div>
          <button className="btn btn-small btn-ghost" onClick={() => nav(`/${sum.index.toLowerCase()}`)}>← {sum.index}</button>
          <h1 style={{ marginTop: 8 }}>{sum.name}</h1>
          <p>{sum.strategy_key} · {sum.family} · {sum.lots} lot · {sum.mode}</p>
        </div>
        <div style={{ textAlign: "right" }}>
          <div className="tile-label">Booked P&L</div>
          <div className={`num ${up ? "pos" : "neg"}`} style={{ fontSize: 34, fontWeight: 800 }}>{inr(sum.booked, { sign: up })}</div>
        </div>
      </div>

      <div className="seg" style={{ marginBottom: 16 }}>
        {TABS.map((t) => <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>{t}</button>)}
      </div>

      {tab === "Overview" && (
        <>
          <div className="tile-row">
            <Stat label="Trades" value={sum.trades} />
            <Stat label="Win rate" value={`${sum.win_rate}%`} />
            <Stat label="Profit factor" value={sum.profit_factor} tone={sum.profit_factor >= 1 ? "pos" : "neg"} />
            <Stat label="Avg win" value={inrCompact(sum.avg_win)} tone="pos" />
            <Stat label="Avg loss" value={inrCompact(sum.avg_loss)} tone="neg" />
            <Stat label="Worst fall" value={inrCompact(sum.worst_fall)} tone="neg" />
            <Stat label="Max capital" value={inrCompact(sum.max_capital_used)} />
            <Stat label="CE / PE" value={`${sum.ce_count}/${sum.pe_count}`} />
          </div>
          <section className="panel">
            <div className="panel-head"><h2>Equity curve</h2><span className="muted" style={{ fontSize: 12 }}>{sum.days_run} days</span></div>
            {curve.length > 1 ? <LineChart data={curve} height={240} color={up ? "var(--profit)" : "var(--loss)"} /> : <p className="muted">Not enough data.</p>}
          </section>
        </>
      )}

      {tab === "Trades" && (
        <div className="dash-grid" style={{ gridTemplateColumns: sel ? "1fr 1fr" : "1fr" }}>
          <section className="panel">
            <div className="panel-head"><h2>Trades</h2><span className="muted" style={{ fontSize: 12 }}>{trades.length}</span></div>
            <div className="table-scroll">
              <table className="table">
                <thead><tr><th>Date</th><th>Contract</th><th className="num">Entry</th><th className="num">Exit</th><th className="num">Net</th><th>Reason</th></tr></thead>
                <tbody>
                  {trades.map((t) => (
                    <tr key={t.id} onClick={() => openTrade(t)} style={{ cursor: "pointer", background: sel?.id === t.id ? "var(--panel-2)" : "" }}>
                      <td className="muted">{t.session_date}</td>
                      <td><span className={`badge badge-${t.option_type.toLowerCase()}`}>{t.option_type}</span> {t.strike}</td>
                      <td className="num">{t.entry_premium}</td>
                      <td className="num">{t.exit_premium ?? "—"}</td>
                      <td className={`num ${t.net_pnl >= 0 ? "pos" : "neg"}`}>{inr(t.net_pnl)}</td>
                      <td className="muted" style={{ fontSize: 11 }}>{t.exit_reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {sel && (
            <section className="panel">
              <div className="panel-head">
                <h2>{sel.option_type} {sum.index} {sel.strike}</h2>
                <button className="icon-btn" onClick={() => setSel(null)}>✕</button>
              </div>
              <div className="tile-row" style={{ gridTemplateColumns: "1fr 1fr 1fr" }}>
                <Stat label="Entry" value={sel.entry_premium} />
                <Stat label="Peak" value={sel.premium_peak} tone="pos" />
                <Stat label="Net" value={inr(sel.net_pnl)} tone={sel.net_pnl >= 0 ? "pos" : "neg"} />
              </div>
              <p className="panel-sub">Premium with entry ▲ / exit ▼ and target (green) / stop (red) levels.</p>
              {prem ? <PremiumChart data={prem} /> : <div className="muted">Loading chart…</div>}
              <div className="form-actions" style={{ marginTop: 12 }}>
                <button className="btn btn-primary" onClick={() => alert("AI Review arrives in Phase 10.")}>✦ AI Review</button>
              </div>
            </section>
          )}
        </div>
      )}

      {tab === "Parameters" && (
        <section className="panel">
          <div className="panel-head"><h2>Parameters</h2></div>
          <table className="table">
            <tbody>
              {Object.entries(sum.params).map(([k, v]) => (
                <tr key={k}><td style={{ fontWeight: 600 }}>{k}</td><td className="num">{String(v)}</td></tr>
              ))}
              <tr><td style={{ fontWeight: 600 }}>run_weekdays</td><td className="num">{(sum.run_weekdays || []).join(", ")}</td></tr>
            </tbody>
          </table>
        </section>
      )}

      {tab === "Logs" && (
        <section className="panel">
          <div className="panel-head"><h2>Logs</h2></div>
          <p className="muted">Per-variant alerts and signal logs surface here — see the Scheduler alerts feed for live activity.</p>
        </section>
      )}
    </div>
  );
}
