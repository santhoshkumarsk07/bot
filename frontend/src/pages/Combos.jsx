import { useEffect, useState } from "react";
import { api } from "../api.js";
import { inr } from "../format.js";
import LineChart from "../components/LineChart.jsx";
import { HeatTable } from "../components/charts.jsx";

export default function Combos() {
  const [variants, setVariants] = useState([]);
  const [sel, setSel] = useState([]);
  const [res, setRes] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => { api("/api/options/variants").then((v) => {
    setVariants(v);
    setSel(v.slice(0, 2).map((x) => x.id));
  }).catch((e) => setError(e.message)); }, []);

  useEffect(() => {
    if (sel.length >= 2) api("/api/options/combos", { method: "POST", body: { ids: sel } }).then(setRes).catch((e) => setError(e.message));
    else setRes(null);
  }, [sel]);

  function toggle(id) {
    setSel((s) => s.includes(id) ? s.filter((x) => x !== id) : s.length < 3 ? [...s, id] : s);
  }

  const curve = res ? res.combined_curve.map((p, i) => ({ x: i, y: p.equity })) : [];
  const corrRows = res ? res.correlation.names.map((n, i) => ({ name: n, i })) : [];

  return (
    <div className="rise">
      <div className="page-head"><h1>Combos</h1><p>Combine 2–3 strategies and see joint performance.</p></div>
      {error && <div className="alert alert-error">{error}</div>}

      <section className="panel">
        <div className="panel-head"><h2>Pick strategies (max 3)</h2></div>
        <div className="cmdk-chips">
          {variants.map((v) => (
            <button key={v.id} className={`cmdk-chip ${sel.includes(v.id) ? "active" : ""}`} onClick={() => toggle(v.id)}>{v.name}</button>
          ))}
        </div>
      </section>

      {res && (
        <>
          <div className="tile-row" style={{ gridTemplateColumns: "1fr 1fr" }}>
            <div className="tile"><div className="tile-label">Combined P&L</div>
              <div className={`tile-value ${res.combined_total >= 0 ? "pos" : "neg"}`}>{inr(res.combined_total)}</div></div>
            <div className="tile"><div className="tile-label">Best single</div>
              <div className={`tile-value ${res.best_single >= 0 ? "pos" : "neg"}`}>{inr(res.best_single)}</div></div>
          </div>

          <section className="panel">
            <div className="panel-head"><h2>Combined equity</h2></div>
            <LineChart data={curve} height={240} color={res.combined_total >= 0 ? "var(--profit)" : "var(--loss)"} />
          </section>

          <section className="panel">
            <div className="panel-head"><h2>Daily P&L correlation</h2></div>
            <HeatTable
              cols={res.correlation.names}
              rows={corrRows}
              getCells={(r) => res.correlation.matrix[r.i].map((v) => Math.round(v * 100))}
            />
            <p className="hint" style={{ marginTop: 10 }}>Values are correlation × 100. Lower correlation between strategies means better diversification.</p>
          </section>
        </>
      )}
    </div>
  );
}
