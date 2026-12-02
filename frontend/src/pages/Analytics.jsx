import { useEffect, useState } from "react";
import { api } from "../api.js";
import { inr, inrCompact } from "../format.js";
import LineChart from "../components/LineChart.jsx";
import { DivergingBars, VBars, CalendarHeatmap } from "../components/charts.jsx";

function KPI({ label, value, tone }) {
  return (
    <div className="tile"><div className="tile-label">{label}</div>
      <div className={`tile-value ${tone || ""}`} style={{ fontSize: 20 }}>{value}</div></div>
  );
}

export default function Analytics() {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/api/options/analytics").then(setD).catch((e) => setError(e.message)); }, []);
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!d) return <div className="muted">Loading analytics…</div>;

  const equity = d.equity_curve.map((p, i) => ({ x: i, y: p.equity }));
  const under = d.equity_curve.map((p, i) => ({ x: i, y: p.drawdown }));

  return (
    <div className="rise">
      <div className="page-head"><h1>Options Analytics</h1><p>Every trade, net of charges.</p></div>

      <div className="tile-row">
        <KPI label="Net P&L" value={inr(d.booked_pnl)} tone={d.booked_pnl >= 0 ? "pos" : "neg"} />
        <KPI label="Trades" value={d.trades} />
        <KPI label="Win rate" value={`${d.win_rate}%`} />
        <KPI label="Avg / trade" value={inr(d.avg_per_trade)} tone={d.avg_per_trade >= 0 ? "pos" : "neg"} />
        <KPI label="Avg / day" value={inr(d.avg_per_day)} tone={d.avg_per_day >= 0 ? "pos" : "neg"} />
        <KPI label="CE vs PE" value={`${inrCompact(d.ce_pnl)} / ${inrCompact(d.pe_pnl)}`} />
        <KPI label="Move multiple" value={d.move_multiplier} />
      </div>

      <section className="panel">
        <div className="panel-head"><h2>Daily P&L calendar</h2><span className="muted" style={{ fontSize: 12 }}>{d.calendar.length} trading days</span></div>
        <CalendarHeatmap data={d.calendar} />
      </section>

      <div className="dash-grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <section className="panel">
          <div className="panel-head"><h2>Equity curve</h2></div>
          <LineChart data={equity} height={200} color={d.booked_pnl >= 0 ? "var(--profit)" : "var(--loss)"} />
          <div className="panel-sub" style={{ marginTop: 10 }}>Underwater drawdown</div>
          <LineChart data={under} height={110} color="var(--loss)" />
        </section>

        <section className="panel">
          <div className="panel-head"><h2>Trade outcomes</h2></div>
          <VBars data={d.outcome_histogram} valueKey="count" colored={false} height={150} />
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--text-lo)", marginTop: 4 }}>
            {d.outcome_histogram.map((h) => <span key={h.label}>{h.label}</span>)}
          </div>
        </section>
      </div>

      <div className="dash-grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <section className="panel"><div className="panel-head"><h2>By weekday</h2></div><DivergingBars data={d.by_weekday} /></section>
        <section className="panel"><div className="panel-head"><h2>By hour</h2></div><DivergingBars data={d.by_hour} /></section>
        <section className="panel"><div className="panel-head"><h2>By index</h2></div><DivergingBars data={d.by_index} /></section>
        <section className="panel"><div className="panel-head"><h2>Expiry vs non-expiry</h2></div><DivergingBars data={d.by_expiry} /></section>
      </div>

      <section className="panel">
        <div className="panel-head"><h2>By premium bucket</h2></div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(130px,1fr))", gap: 10 }}>
          {d.premium_buckets.map((b) => (
            <div key={b.label} className="tile" style={{ margin: 0 }}>
              <div className="tile-label">₹{b.label}</div>
              <div className={`num ${b.pnl >= 0 ? "pos" : "neg"}`} style={{ fontSize: 16, fontWeight: 700, fontFamily: "var(--font-mono)" }}>{inrCompact(b.pnl)}</div>
              <div className="tile-sub">{b.trades} trades</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
