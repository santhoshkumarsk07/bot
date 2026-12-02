import { useEffect, useState } from "react";
import { api } from "../api.js";
import { inr } from "../format.js";
import LineChart from "../components/LineChart.jsx";

const WD = ["Mon", "Tue", "Wed", "Thu", "Fri"];

export default function WhatIf() {
  const [filters, setFilters] = useState({ entry_after: "", entry_before: "", skip_weekdays: [] });
  const [res, setRes] = useState(null);
  const [error, setError] = useState("");

  async function run(f = filters) {
    setError("");
    try {
      setRes(await api("/api/options/whatif", { method: "POST", body: f }));
    } catch (e) { setError(e.message); }
  }
  useEffect(() => { run({}); }, []);

  function toggleWd(i) {
    setFilters((f) => {
      const s = f.skip_weekdays.includes(i) ? f.skip_weekdays.filter((x) => x !== i) : [...f.skip_weekdays, i];
      return { ...f, skip_weekdays: s };
    });
  }

  const actual = res ? res.actual_curve.map((p, i) => ({ x: i, y: p.equity })) : [];
  const filtered = res ? res.filtered_curve.map((p, i) => ({ x: i, y: p.equity })) : [];
  const up = res && res.improvement >= 0;

  return (
    <div className="rise">
      <div className="page-head"><h1>What-If Lab</h1><p>Apply filters and see the counterfactual equity curve.</p></div>
      {error && <div className="alert alert-error">{error}</div>}

      <div className="dash-grid" style={{ gridTemplateColumns: "320px 1fr" }}>
        <section className="panel">
          <div className="panel-head"><h2>Filters</h2></div>
          <label>No entries before
            <input type="time" value={filters.entry_after} onChange={(e) => setFilters((f) => ({ ...f, entry_after: e.target.value }))} />
          </label>
          <label>No new entries after
            <input type="time" value={filters.entry_before} onChange={(e) => setFilters((f) => ({ ...f, entry_before: e.target.value }))} />
          </label>
          <div className="tile-label" style={{ marginBottom: 6 }}>Skip weekdays</div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 14 }}>
            {WD.map((d, i) => (
              <button key={d} className={`cmdk-chip ${filters.skip_weekdays.includes(i) ? "active" : ""}`} onClick={() => toggleWd(i)}>{d}</button>
            ))}
          </div>
          <button className="btn btn-primary btn-block" onClick={() => run()}>Apply</button>
        </section>

        <section className="panel">
          {res && (
            <>
              <div style={{ display: "flex", alignItems: "baseline", gap: 12, marginBottom: 10 }}>
                <div className={`num ${res.filtered_total >= 0 ? "pos" : "neg"}`} style={{ fontSize: 36, fontWeight: 800 }}>{inr(res.filtered_total)}</div>
                <span className={`badge ${up ? "badge-live" : "badge-rejected"}`}>
                  {up ? "+" : ""}{res.improvement_pct}% vs actual
                </span>
                <span className="muted" style={{ fontSize: 12 }}>removed {res.removed_trades} trades · kept {res.kept_trades}</span>
              </div>
              <div className="chart-legend">
                <span><span className="legend-dot" style={{ background: "var(--text-lo)" }} />Actual</span>
                <span><span className="legend-dot" style={{ background: "var(--brand)" }} />With filter</span>
              </div>
              <div style={{ position: "relative" }}>
                <LineChart data={actual} height={260} color="var(--text-lo)" />
                <div style={{ position: "absolute", inset: 0 }}><LineChart data={filtered} height={260} color="var(--brand)" /></div>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
