import { useEffect, useState } from "react";
import { api } from "../api.js";
import { inr, inrCompact } from "../format.js";
import { VBars } from "../components/charts.jsx";

function Tile({ label, value, tone }) {
  return (
    <div className="tile"><div className="tile-label">{label}</div>
      <div className={`tile-value ${tone || ""}`} style={{ fontSize: 19 }}>{value}</div></div>
  );
}

export default function Chronicle() {
  const [d, setD] = useState(null);
  const [gran, setGran] = useState("daily");
  const [error, setError] = useState("");
  useEffect(() => { api("/api/options/chronicle").then(setD).catch((e) => setError(e.message)); }, []);
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!d) return <div className="muted">Loading…</div>;

  const bars = d[gran];
  const up = d.total >= 0;
  return (
    <div className="rise">
      <div className="page-head"><h1>Chronicle</h1><p>The full options journal.</p></div>

      <div style={{ textAlign: "center", margin: "10px 0 24px" }}>
        <div className="tile-label">Total booked</div>
        <div className={`num ${up ? "pos" : "neg"}`} style={{ fontSize: 56, fontWeight: 800, letterSpacing: "-1px" }}>{inr(d.total, { sign: up })}</div>
      </div>

      <div className="tile-row">
        <Tile label="Win rate" value={`${d.win_rate}%`} />
        <Tile label="Trades" value={d.trades} />
        <Tile label="Wins / Losses" value={`${d.wins}/${d.losses}`} />
        <Tile label="Avg / day" value={inrCompact(d.avg_per_day)} tone={d.avg_per_day >= 0 ? "pos" : "neg"} />
        <Tile label="Best day" value={inrCompact(d.best_day)} tone="pos" />
        <Tile label="Worst day" value={inrCompact(d.worst_day)} tone="neg" />
        <Tile label="Profit factor" value={d.profit_factor} tone={d.profit_factor >= 1 ? "pos" : "neg"} />
        <Tile label="Max drawdown" value={inrCompact(d.max_drawdown)} tone="neg" />
        <Tile label="Deepest dip" value={inrCompact(d.deepest_dip)} tone="neg" />
        <Tile label="Current equity" value={inrCompact(d.current_equity)} tone={up ? "pos" : "neg"} />
      </div>

      <section className="panel">
        <div className="panel-head">
          <h2>P&L bars</h2>
          <div className="seg">
            {["daily", "weekly", "monthly"].map((g) => (
              <button key={g} className={gran === g ? "active" : ""} onClick={() => setGran(g)}>{g}</button>
            ))}
          </div>
        </div>
        <VBars data={bars} valueKey="pnl" height={180} />
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--text-lo)", marginTop: 6 }}>
          <span>{bars[0]?.label}</span><span>{bars[bars.length - 1]?.label}</span>
        </div>
      </section>
    </div>
  );
}
