import { useEffect, useState } from "react";
import { api } from "../api.js";
import { inr, inrCompact } from "../format.js";
import { HeatTable } from "../components/charts.jsx";

const LABELS = {
  trend_up: "Trend up", trend_down: "Trend down", sideways: "Sideways",
  gap_up: "Gap up", gap_down: "Gap down", wild: "Wild", mild_drift: "Mild drift",
};

export default function Regime() {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/api/options/regime").then(setD).catch((e) => setError(e.message)); }, []);
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!d) return <div className="muted">Loading regimes…</div>;

  const active = d.by_regime.filter((r) => r.trades > 0);

  return (
    <div className="rise">
      <div className="page-head"><h1>Market Regime</h1><p>How each strategy performs in different market conditions.</p></div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px,1fr))", gap: 12, marginBottom: 18 }}>
        {active.map((r) => (
          <div key={r.regime} className="tile">
            <div className="tile-label">{LABELS[r.regime]}</div>
            <div className={`num ${r.pnl >= 0 ? "pos" : "neg"}`} style={{ fontSize: 20, fontWeight: 700, fontFamily: "var(--font-mono)" }}>{inrCompact(r.pnl)}</div>
            <div className="tile-sub">{r.trades} trades · {r.win_rate}% win</div>
          </div>
        ))}
      </div>

      <section className="panel">
        <div className="panel-head"><h2>Strategy × regime</h2></div>
        <HeatTable cols={d.regimes.map((r) => LABELS[r])} rows={d.matrix} getCells={(r) => d.regimes.map((rg) => r.cells[rg])} />
      </section>
    </div>
  );
}
