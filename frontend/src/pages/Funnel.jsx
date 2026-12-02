import { useEffect, useState } from "react";
import { api } from "../api.js";

export default function Funnel() {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/api/options/funnel").then(setD).catch((e) => setError(e.message)); }, []);
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!d) return <div className="muted">Loading…</div>;

  const max = Math.max(1, ...d.stages.map((s) => s.count));
  const COLORS = ["#8b5cf6", "#6366f1", "#06b6d4", "#22c55e"];

  return (
    <div className="rise">
      <div className="page-head"><h1>Signal Funnel</h1><p>From rules firing to filled orders.</p></div>

      <section className="panel">
        <div className="panel-head"><h2>Funnel</h2><span className="badge badge-live">{d.fill_rate}% fill</span></div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {d.stages.map((s, i) => (
            <div key={s.label} style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span style={{ width: 110, fontSize: 12, color: "var(--text-lo)" }}>{s.label}</span>
              <div style={{ flex: 1, height: 30, background: "var(--panel-2)", borderRadius: 8, overflow: "hidden" }}>
                <div style={{ width: `${(s.count / max) * 100}%`, height: "100%", background: `linear-gradient(90deg, ${COLORS[i]}, ${COLORS[Math.min(i + 1, 3)]})`, display: "flex", alignItems: "center", paddingLeft: 12, color: "#fff", fontWeight: 700, fontSize: 13 }}>
                  {s.count}
                </div>
              </div>
            </div>
          ))}
        </div>
        <p className="hint" style={{ marginTop: 14 }}>{d.note}</p>
      </section>

      <section className="panel">
        <div className="panel-head"><h2>Entries per strategy</h2></div>
        <table className="table">
          <thead><tr><th>Strategy</th><th className="num">CE</th><th className="num">PE</th><th className="num">Total</th></tr></thead>
          <tbody>
            {d.per_variant.map((v) => (
              <tr key={v.name}>
                <td style={{ fontWeight: 600 }}>{v.name}</td>
                <td className="num"><span className="badge badge-ce">{v.ce}</span></td>
                <td className="num"><span className="badge badge-pe">{v.pe}</span></td>
                <td className="num">{v.ce + v.pe}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {d.missed > 0 && (
        <section className="panel">
          <div className="panel-head"><h2>Missed signals</h2></div>
          <table className="table"><tbody>
            {d.missed_reasons.map((r) => <tr key={r.reason}><td>{r.reason}</td><td className="num">{r.count}</td></tr>)}
          </tbody></table>
        </section>
      )}
    </div>
  );
}
