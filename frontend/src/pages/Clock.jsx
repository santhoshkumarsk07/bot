import { useEffect, useState } from "react";
import { api } from "../api.js";
import { RadialClock, HeatTable } from "../components/charts.jsx";

export default function Clock() {
  const [mode, setMode] = useState("entry");
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api(`/api/options/clock?mode=${mode}`).then(setD).catch((e) => setError(e.message)); }, [mode]);
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!d) return <div className="muted">Loading…</div>;

  return (
    <div className="rise">
      <div className="page-head" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div><h1>Clock</h1><p>P&L by time of day.</p></div>
        <div className="seg">
          <button className={mode === "entry" ? "active" : ""} onClick={() => setMode("entry")}>Entry time</button>
          <button className={mode === "exit" ? "active" : ""} onClick={() => setMode("exit")}>Exit time</button>
        </div>
      </div>

      <div className="dash-grid" style={{ gridTemplateColumns: "360px 1fr" }}>
        <section className="panel"><div className="panel-head"><h2>Radial P&L</h2></div>
          <RadialClock buckets={d.buckets} total={d.total} />
        </section>
        <section className="panel">
          <div className="panel-head"><h2>Weekday × half-hour</h2></div>
          <HeatTable cols={d.bucket_labels} rows={d.weekday_heat} getCells={(r) => r.cells} />
          <div className="panel-sub" style={{ marginTop: 16 }}>Expiry × half-hour</div>
          <HeatTable cols={d.bucket_labels} rows={d.expiry_heat} getCells={(r) => r.cells} />
        </section>
      </div>
    </div>
  );
}
