import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { inr, inrCompact } from "../format.js";
import Sparkline from "../components/Sparkline.jsx";

export default function Family({ index }) {
  const nav = useNavigate();
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    setItems([]);
    api(`/api/options/variants/summaries?index=${index}`).then(setItems).catch((e) => setError(e.message));
  }, [index]);

  const totalBooked = items.reduce((s, v) => s + v.booked, 0);

  return (
    <div className="rise">
      <div className="page-head">
        <h1>{index} Options</h1>
        <p>{items.length} variants · net {inr(totalBooked)} booked (paper)</p>
      </div>
      {error && <div className="alert alert-error">{error}</div>}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 14 }}>
        {items.map((v) => {
          const up = v.booked >= 0;
          const winBar = Math.max(4, Math.min(96, v.win_rate));
          return (
            <div key={v.id} className="panel" style={{ cursor: "pointer", margin: 0 }}
                 onClick={() => nav(`/variant/${v.id}`)}>
              <div className="panel-head" style={{ marginBottom: 8 }}>
                <div>
                  <div style={{ fontWeight: 700 }}>{v.name}</div>
                  <div className="muted" style={{ fontSize: 11 }}>#{v.id} · {v.strategy_key}</div>
                </div>
                <span className={`badge badge-${v.status === "running" ? "live" : "closed"}`}>
                  {v.status === "running" ? v.mode.toUpperCase() : "STOPPED"}
                </span>
              </div>

              <div style={{ fontSize: 12, color: "var(--warn)", marginBottom: 8 }}>
                {Object.entries(v.params).slice(0, 3).map(([k, val]) => `${k}=${val}`).join(" · ")}
              </div>

              <div className={`num ${up ? "pos" : "neg"}`} style={{ fontSize: 26, fontWeight: 800 }}>
                {inr(v.booked, { sign: up })}
              </div>

              <div style={{ margin: "8px 0" }}>
                <Sparkline data={v.sparkline.length > 1 ? v.sparkline : [0, v.booked]} width={228} height={34} />
              </div>

              <div style={{ height: 5, borderRadius: 3, background: "var(--loss)", overflow: "hidden", marginBottom: 8 }}>
                <div style={{ width: `${winBar}%`, height: "100%", background: "var(--profit)" }} />
              </div>

              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--text-lo)" }}>
                <span>{v.trades} trades</span>
                <span>{v.win_rate}% win</span>
                <span>cap {inrCompact(v.max_capital_used)}</span>
                <span className="neg">{inrCompact(v.worst_fall)}</span>
              </div>
            </div>
          );
        })}
        {items.length === 0 && !error && <p className="muted">No {index} variants yet.</p>}
      </div>
    </div>
  );
}
