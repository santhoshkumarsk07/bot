import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { inr } from "../format.js";
import { Scatter } from "../components/charts.jsx";

const CLASS = {
  keep: { label: "Keep", color: "#22c55e" },
  promising: { label: "Promising", color: "#f59e0b" },
  watch: { label: "Watch", color: "#f97316" },
  drop: { label: "Drop", color: "#f43f5e" },
  no_data: { label: "No data", color: "#64748b" },
};

export default function Edge() {
  const nav = useNavigate();
  const [d, setD] = useState(null);
  const [filter, setFilter] = useState("all");
  const [error, setError] = useState("");
  useEffect(() => { api("/api/options/edge").then(setD).catch((e) => setError(e.message)); }, []);
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!d) return <div className="muted">Loading…</div>;

  const order = ["keep", "promising", "watch", "drop", "no_data"];
  const total = d.variants || 1;
  const rows = d.rows.filter((r) => filter === "all" || r.classification === filter);
  const points = d.rows.map((r) => ({
    x: r.win_rate, y: r.pnl_per_trade, size: Math.abs(r.total_pnl),
    color: CLASS[r.classification].color, label: r.name,
  }));

  return (
    <div className="rise">
      <div className="page-head"><h1>Edge</h1><p>Which strategies to keep, watch or drop.</p></div>

      <div style={{ textAlign: "center", marginBottom: 16 }}>
        <div className="num" style={{ fontSize: 48, fontWeight: 800 }}>{d.variants}</div>
        <div className="tile-label">strategies classified</div>
      </div>

      <div style={{ display: "flex", height: 16, borderRadius: 8, overflow: "hidden", marginBottom: 6 }}>
        {order.map((c) => {
          const w = (d.counts[c] / total) * 100;
          return w > 0 ? <div key={c} style={{ width: `${w}%`, background: CLASS[c].color }} title={`${CLASS[c].label}: ${d.counts[c]}`} /> : null;
        })}
      </div>
      <div className="cmdk-chips" style={{ marginBottom: 18 }}>
        <button className={`cmdk-chip ${filter === "all" ? "active" : ""}`} onClick={() => setFilter("all")}>All</button>
        {order.map((c) => (
          <button key={c} className={`cmdk-chip ${filter === c ? "active" : ""}`} onClick={() => setFilter(c)}>
            <span className="legend-dot" style={{ background: CLASS[c].color, borderRadius: "50%" }} />
            {CLASS[c].label} {d.counts[c]}
          </button>
        ))}
      </div>

      <section className="panel">
        <div className="panel-head"><h2>Win rate vs P&L per trade</h2><span className="muted" style={{ fontSize: 12 }}>bubble = total P&L</span></div>
        <Scatter points={points} xlabel="win rate %" ylabel="₹ / trade" />
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px,1fr))", gap: 14 }}>
        {rows.map((r) => (
          <div key={r.id} className="panel" style={{ margin: 0, cursor: "pointer" }} onClick={() => nav(`/variant/${r.id}`)}>
            <div className="panel-head" style={{ marginBottom: 8 }}>
              <div style={{ fontWeight: 700 }}>{r.name}</div>
              <span className="badge" style={{ background: CLASS[r.classification].color + "22", color: CLASS[r.classification].color }}>
                {CLASS[r.classification].label}
              </span>
            </div>
            <div className={`num ${r.total_pnl >= 0 ? "pos" : "neg"}`} style={{ fontSize: 22, fontWeight: 800 }}>{inr(r.total_pnl)}</div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--text-lo)", marginTop: 8 }}>
              <span>{r.trades} trades</span><span>PF {r.profit_factor}</span><span>{r.win_rate}% win</span>
              <span style={{ color: r.trend === "improving" ? "var(--profit)" : r.trend === "fading" ? "var(--loss)" : "var(--text-lo)" }}>
                {r.trend === "improving" ? "↑ improving" : r.trend === "fading" ? "↓ fading" : "→ flat"}
              </span>
            </div>
          </div>
        ))}
      </div>

      <section className="panel">
        <div className="panel-head"><h2>Classification rule</h2></div>
        <p className="muted" style={{ fontSize: 13, margin: 0 }}>
          Needs ≥ {d.rule.min_trades} trades over ≥ {d.rule.min_days} days. <b style={{ color: CLASS.keep.color }}>Keep</b>: {d.rule.keep}.{" "}
          <b style={{ color: CLASS.promising.color }}>Promising</b>: {d.rule.promising}.{" "}
          <b style={{ color: CLASS.watch.color }}>Watch</b>: {d.rule.watch}.{" "}
          <b style={{ color: CLASS.drop.color }}>Drop</b>: {d.rule.drop}.
        </p>
      </section>
    </div>
  );
}
