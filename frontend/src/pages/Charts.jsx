import { useEffect, useState } from "react";
import { api } from "../api.js";
import { num } from "../format.js";
import TVChart from "../components/TVChart.jsx";
import ExpandableChart from "../components/ExpandableChart.jsx";

export default function Charts() {
  const [universe, setUniverse] = useState(null);
  const [symbol, setSymbol] = useState("NIFTY");
  const [interval, setIntervalState] = useState("1d");
  const [typed, setTyped] = useState("");
  const [meta, setMeta] = useState(null);

  useEffect(() => { api("/api/market/universe").then(setUniverse).catch(() => {}); }, []);

  const pickTyped = () => { if (typed.trim()) { setSymbol(typed.trim().toUpperCase()); setTyped(""); } };
  const up = meta && meta.chg >= 0;

  return (
    <div className="rise">
      <div className="page-head" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
        <div><h1>Charts</h1><p>TradingView-grade charts on real market data — any index, NSE/BSE stock, or global ticker. Click ⤢ to expand.</p></div>
        {meta && (
          <div style={{ textAlign: "right" }}>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 26, fontWeight: 800 }}>{num(meta.price, 2)}</div>
            <div className={up ? "pos" : "neg"} style={{ fontSize: 13, fontFamily: "var(--font-mono)" }}>
              {up ? "+" : ""}{num(meta.chg, 2)} ({up ? "+" : ""}{num(meta.chgPct, 2)}%)
            </div>
          </div>
        )}
      </div>

      <section className="panel">
        <div className="panel-head" style={{ gap: 12, flexWrap: "wrap" }}>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <strong style={{ fontSize: 16 }}>{symbol}</strong>
            {meta && <span className={`badge ${meta.source === "yfinance" ? "badge-live" : "badge-synthetic"}`}>{meta.source === "yfinance" ? "LIVE DATA" : "SYNTHETIC"}</span>}
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)} style={{ maxWidth: 220 }}>
              <option value={symbol}>{symbol}</option>
              {universe && Object.entries(universe.groups).map(([g, items]) => (
                <optgroup key={g} label={g}>
                  {items.map((it) => <option key={it.s} value={it.s}>{it.n} ({it.s})</option>)}
                </optgroup>
              ))}
            </select>
            <input value={typed} onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => e.key === "Enter" && pickTyped()}
                   placeholder="any ticker e.g. TCS.NS" style={{ width: 160 }} />
            <button className="btn btn-small" onClick={pickTyped}>Load</button>
          </div>
          <div className="seg">
            {(universe?.intervals || ["5m", "15m", "1h", "1d", "1wk"]).map((iv) => (
              <button key={iv} className={interval === iv ? "active" : ""} onClick={() => setIntervalState(iv)}>{iv}</button>
            ))}
          </div>
        </div>
        <ExpandableChart label={`${symbol} · ${interval}`} inlineHeight={480}
          render={(h) => <TVChart symbol={symbol} interval={interval} height={h} onMeta={setMeta} />} />
        <p className="hint" style={{ marginTop: 8 }}>{universe?.note}</p>
      </section>
    </div>
  );
}
