import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { inr, num } from "../format.js";
import ExpandableChart from "../components/ExpandableChart.jsx";

const POLL_MS = 4000;
const SUG_SEV = { good: "var(--profit)", warn: "var(--warn)", bad: "var(--loss)", info: "var(--brand)" };

// compact intraday index candles with a live spot line
function DeskChart({ bars, spot }) {
  if (!bars || bars.length < 2) return <div className="muted" style={{ padding: 40, textAlign: "center" }}>Waiting for the session to open…</div>;
  const width = 900, height = 300;
  const pad = { top: 12, right: 60, bottom: 22, left: 8 };
  const innerW = width - pad.left - pad.right, priceH = height - pad.top - pad.bottom;
  const n = bars.length;
  const highs = bars.map((b) => b.h), lows = bars.map((b) => b.l);
  let maxP = Math.max(...highs, spot), minP = Math.min(...lows, spot);
  const padP = (maxP - minP) * 0.08 || 1; maxP += padP; minP -= padP;
  const slot = innerW / Math.max(n, 1);
  const bw = Math.max(1, Math.min(slot * 0.6, 10));
  const x = (i) => pad.left + slot * i + slot / 2;
  const yP = (p) => pad.top + priceH - ((p - minP) / (maxP - minP || 1)) * priceH;
  const ticks = Array.from({ length: 5 }, (_, i) => { const p = minP + ((maxP - minP) / 4) * i; return { p, y: yP(p) }; });
  const labelEvery = Math.max(1, Math.floor(n / 7));

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="chart" preserveAspectRatio="xMidYMid meet" role="img" aria-label="index chart">
      {ticks.map((t, i) => (
        <g key={i}>
          <line x1={pad.left} x2={width - pad.right} y1={t.y} y2={t.y} className="grid-line" />
          <text x={width - pad.right + 5} y={t.y + 3} className="axis-label">{Math.round(t.p).toLocaleString("en-IN")}</text>
        </g>
      ))}
      {bars.map((d, i) => {
        const up = d.c >= d.o; const yO = yP(d.o), yC = yP(d.c);
        return (
          <g key={i} className={up ? "candle-up" : "candle-down"}>
            <line x1={x(i)} x2={x(i)} y1={yP(d.h)} y2={yP(d.l)} strokeWidth="1" />
            <rect x={x(i) - bw / 2} y={Math.min(yO, yC)} width={bw} height={Math.max(1, Math.abs(yC - yO))} />
          </g>
        );
      })}
      {/* live spot line */}
      <line x1={pad.left} x2={width - pad.right} y1={yP(spot)} y2={yP(spot)} stroke="var(--brand)" strokeWidth="1" strokeDasharray="4 3" opacity="0.8" />
      <rect x={width - pad.right} y={yP(spot) - 9} width={pad.right} height="18" fill="var(--brand)" rx="3" />
      <text x={width - pad.right + 4} y={yP(spot) + 4} style={{ fill: "#fff", fontSize: 11, fontWeight: 700 }}>{Math.round(spot).toLocaleString("en-IN")}</text>
      {bars.map((d, i) => i % labelEvery === 0 ? (
        <text key={`x${i}`} x={x(i)} y={height - 6} className="axis-label" textAnchor="middle">{d.label}</text>
      ) : null)}
    </svg>
  );
}

// where the live premium sits between stop and target
function LevelBar({ stop, entry, target, premium }) {
  const lo = Math.min(stop, premium), hi = Math.max(target, premium);
  const span = hi - lo || 1;
  const pct = (v) => `${Math.max(0, Math.min(100, ((v - lo) / span) * 100))}%`;
  return (
    <div style={{ marginTop: 8 }}>
      <div style={{ position: "relative", height: 8, borderRadius: 6, background: "linear-gradient(90deg, var(--loss), var(--panel-2) 45% 55%, var(--profit))" }}>
        {[{ v: entry, c: "var(--text-mid)", lbl: "entry" }, { v: premium, c: "var(--brand)", lbl: "now" }].map((m) => (
          <div key={m.lbl} title={`${m.lbl} ₹${num(m.v, 2)}`} style={{ position: "absolute", left: pct(m.v), top: -3, width: 3, height: 14, background: m.c, transform: "translateX(-50%)", borderRadius: 2 }} />
        ))}
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--text-lo)", marginTop: 3 }}>
        <span>SL ₹{num(stop, 1)}</span><span>now ₹{num(premium, 1)}</span><span>TP ₹{num(target, 1)}</span>
      </div>
    </div>
  );
}

// CE vs PE premium path for the selected strike (shared ₹ axis)
function PremiumChart({ series, height = 220 }) {
  if (!series || series.length < 2) return <div className="muted" style={{ padding: 24, textAlign: "center", fontSize: 12 }}>Premium path appears once the session has data.</div>;
  const width = 900, pad = { top: 12, right: 54, bottom: 20, left: 46 };
  const innerW = width - pad.left - pad.right, innerH = height - pad.top - pad.bottom;
  const n = series.length;
  const vals = series.flatMap((p) => [p.ce, p.pe]);
  let max = Math.max(...vals), min = Math.min(...vals, 0);
  const padV = (max - min) * 0.08 || 1; max += padV;
  const x = (i) => pad.left + (i / (n - 1)) * innerW;
  const y = (v) => pad.top + innerH - ((v - min) / (max - min || 1)) * innerH;
  const line = (key) => series.map((p, i) => `${i === 0 ? "M" : "L"} ${x(i).toFixed(1)} ${y(p[key]).toFixed(1)}`).join(" ");
  const ticks = Array.from({ length: 4 }, (_, i) => { const v = min + ((max - min) / 3) * i; return { v, yy: y(v) }; });
  const labelEvery = Math.max(1, Math.floor(n / 7));
  return (
    <div>
      <div className="chart-legend" style={{ marginBottom: 4 }}>
        <span><span className="legend-dot" style={{ background: "#22c55e" }} /> CE</span>
        <span><span className="legend-dot" style={{ background: "#f43f5e" }} /> PE</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="chart" preserveAspectRatio="xMidYMid meet" role="img" aria-label="CE and PE premium chart">
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={pad.left} x2={width - pad.right} y1={t.yy} y2={t.yy} className="grid-line" />
            <text x={pad.left - 6} y={t.yy + 3} className="axis-label" textAnchor="end">₹{Math.round(t.v)}</text>
          </g>
        ))}
        <path d={line("ce")} fill="none" stroke="#22c55e" strokeWidth="2" />
        <path d={line("pe")} fill="none" stroke="#f43f5e" strokeWidth="2" />
        {series.map((p, i) => i % labelEvery === 0 ? (
          <text key={i} x={x(i)} y={height - 5} className="axis-label" textAnchor="middle">{p.t}</text>
        ) : null)}
      </svg>
    </div>
  );
}

export default function ChartDesk() {
  const [index, setIndex] = useState("NIFTY");
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [form, setForm] = useState({ option_type: "CE", strike: "", lots: 1, tp_pct: 40, sl_pct: 25 });
  const [busy, setBusy] = useState(false);
  const [prem, setPrem] = useState(null);
  const [live, setLive] = useState(null);
  const [ai, setAi] = useState(null);
  const [aiBusy, setAiBusy] = useState(false);
  const timer = useRef(null);

  async function loadAi() {
    setAiBusy(true);
    try { setAi(await api("/api/options/ai/suggest", { method: "POST", body: { index: idxRef.current } })); }
    catch { /* keep prior */ }
    finally { setAiBusy(false); }
  }
  const idxRef = useRef(index);
  idxRef.current = index;

  useEffect(() => {
    const q = form.strike ? `&strike=${form.strike}` : "";
    api(`/api/options/desk/premium?index=${index}${q}`).then(setPrem).catch(() => setPrem(null));
  }, [index, form.strike]);

  // Live NSE chain (real traded premiums) — NIFTY only; refreshes with the poll.
  useEffect(() => {
    let alive = true;
    const pull = () => api(`/api/options/desk/live-chain?index=${index}`).then((d) => alive && setLive(d)).catch(() => alive && setLive(null));
    pull();
    const t = setInterval(pull, 15000);
    return () => { alive = false; clearInterval(t); };
  }, [index]);

  // Refresh AI suggestions on index change and whenever positions open/close.
  useEffect(() => { loadAi(); /* eslint-disable-next-line */ }, [index, state?.positions?.length, state?.market_open]);

  async function refresh() {
    try {
      const s = await api("/api/options/desk/refresh", { method: "POST", body: { index: idxRef.current } });
      setState(s);
      if (s.auto_closed && s.auto_closed.length) {
        setMsg(`Auto-exit: ${s.auto_closed.map((c) => `${c.exit_reason} ${inr(c.net_pnl)}`).join(", ")}`);
      }
    } catch (e) { setError(e.message); }
  }

  useEffect(() => {
    refresh();
    timer.current = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [index]);

  async function buy(e) {
    e.preventDefault();
    setBusy(true); setError(""); setMsg("");
    try {
      const body = { index, option_type: form.option_type, lots: Number(form.lots),
        tp_pct: Number(form.tp_pct), sl_pct: Number(form.sl_pct) };
      if (form.strike) body.strike = Number(form.strike);
      const pos = await api("/api/options/desk/order", { method: "POST", body });
      setMsg(`Bought ${pos.symbol} @ ₹${pos.premium}`);
      await refresh();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function exit(id) {
    setError(""); setMsg("");
    try { const r = await api(`/api/options/desk/positions/${id}/exit`, { method: "POST" });
      setMsg(`Exited · ${inr(r.net_pnl)}`); await refresh();
    } catch (e) { setError(e.message); }
  }

  const s = state;
  return (
    <div className="rise">
      <div className="page-head" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div><h1>Chart Desk</h1><p>Semi-algo: you pick the entry, the desk manages the exit. Paper fills at the live premium, Indian charges applied, and every position auto-exits on its target, stop, or the 15:20 square-off.</p></div>
        <div className="seg">
          <button className={index === "NIFTY" ? "active" : ""} onClick={() => setIndex("NIFTY")}>Nifty</button>
          <button className={index === "SENSEX" ? "active" : ""} onClick={() => setIndex("SENSEX")}>Sensex</button>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert" style={{ borderColor: "var(--brand)" }}>{msg}</div>}

      {!s ? <section className="panel"><p className="muted">Loading desk…</p></section> : (
        <div className="dash-grid" style={{ gridTemplateColumns: "1fr 320px" }}>
          {/* chart + positions */}
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <section className="panel">
              <div className="panel-head" style={{ alignItems: "center" }}>
                <div>
                  <h2 style={{ margin: 0 }}>{s.index} · {num(s.spot, 2)}</h2>
                  <span className="panel-sub" style={{ display: "block", margin: "3px 0 0" }}>
                    {s.date} · {s.now} IST · ATM {s.atm} · exp {s.expiry}
                  </span>
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  {s.data_source && <span className={`badge ${s.data_source.startsWith("real") ? "badge-live" : "badge-synthetic"}`}>
                    {s.data_source === "real_intraday" ? "REAL · NSE/BSE" : s.data_source === "real_daily" ? "REAL · daily" : "SYNTHETIC"}
                  </span>}
                  <span className={`badge ${s.market_open ? "badge-live" : "badge-closed"}`}>{s.market_open ? "LIVE" : "CLOSED"}</span>
                </div>
              </div>
              <DeskChart bars={s.bars} spot={s.spot} />
              {!s.market_open && <p className="hint" style={{ marginTop: 6 }}>{s.note}</p>}
            </section>

            <section className="panel">
              <div className="panel-head">
                <h2>Premium chart — {prem ? prem.strike : (form.strike || s.atm)}</h2>
                <span className="panel-sub" style={{ margin: 0 }}>
                  {prem ? `CE ₹${prem.series.at(-1)?.ce ?? "–"} · PE ₹${prem.series.at(-1)?.pe ?? "–"} · exp ${prem.expiry}` : ""}
                </span>
              </div>
              <ExpandableChart label={`Premium · ${prem ? prem.strike : (form.strike || s.atm)}`} inlineHeight={220}
                render={(h) => <PremiumChart series={prem?.series} height={h} />} />
              <p className="hint" style={{ marginTop: 8 }}>CE and PE premium for the selected strike (pick one in the ticket or chain) priced from real spot and India VIX.</p>
            </section>

            <section className="panel">
              <div className="panel-head"><h2>Open positions</h2>
                <span className={`tile-value ${s.realized_today >= 0 ? "pos" : "neg"}`} style={{ fontSize: 16 }}>booked today {inr(s.realized_today)}</span>
              </div>
              {s.positions.length === 0 ? <p className="muted">Flat. Place a trade from the ticket →</p> : (
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  {s.positions.map((p) => (
                    <div key={p.id} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: "12px 14px" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <div>
                          <span className={`badge badge-${p.option_type.toLowerCase()}`}>{p.option_type}</span>
                          <strong style={{ marginLeft: 8 }}>{p.strike}</strong>
                          <span className="muted" style={{ marginLeft: 8, fontSize: 12 }}>{p.quantity} qty · entry ₹{num(p.entry_premium, 2)}</span>
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                          <div style={{ textAlign: "right" }}>
                            <div className={`tile-value ${p.unrealized_net >= 0 ? "pos" : "neg"}`} style={{ fontSize: 18 }}>{inr(p.unrealized_net)}</div>
                            <div className="tile-sub">now ₹{num(p.premium, 2)}</div>
                          </div>
                          <button className="btn btn-small" onClick={() => exit(p.id)}>Exit</button>
                        </div>
                      </div>
                      {p.target_premium != null && p.stop_premium != null && (
                        <LevelBar stop={p.stop_premium} entry={p.entry_premium} target={p.target_premium} premium={p.premium} />
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="panel">
              <div className="panel-head" style={{ alignItems: "center" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <h2 style={{ margin: 0 }}>✦ AI copilot</h2>
                  {ai && <span className={`badge ${ai.generated_by === "claude" ? "badge-live" : "badge-paper"}`}>{ai.generated_by === "claude" ? `Claude · ${ai.model}` : "local"}</span>}
                </div>
                <button className="btn btn-small" disabled={aiBusy} onClick={loadAi}>{aiBusy ? "…" : "Refresh"}</button>
              </div>
              {!ai ? <p className="muted">Reading the desk…</p> : (
                <>
                  {ai.narrative && <p style={{ fontSize: 13.5, lineHeight: 1.5, color: "var(--text-hi)" }}>{ai.narrative}</p>}
                  {ai.note && <p className="hint">{ai.note}</p>}
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {ai.suggestions.map((sg, i) => {
                      const sv = SUG_SEV[sg.severity] || SUG_SEV.info;
                      return (
                        <div key={i} style={{ display: "flex", gap: 10, padding: "9px 11px", borderRadius: 9,
                          border: "1px solid var(--border)", borderLeft: `3px solid ${sv}`, background: "var(--panel-2)" }}>
                          <span style={{ width: 7, height: 7, borderRadius: "50%", marginTop: 5, flexShrink: 0, background: sv }} />
                          <div>
                            <div style={{ fontWeight: 700, fontSize: 12.5 }}>{sg.title}</div>
                            <div style={{ fontSize: 12, color: "var(--text-mid)", marginTop: 1 }}>{sg.detail}</div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </>
              )}
            </section>
          </div>

          {/* order ticket + chain */}
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <section className="panel">
              <div className="panel-head"><h2>Order ticket</h2><span className="badge badge-paper">PAPER</span></div>
              <form onSubmit={buy}>
                <div className="seg" style={{ width: "100%", marginBottom: 12 }}>
                  <button type="button" className={form.option_type === "CE" ? "active" : ""} style={{ flex: 1 }} onClick={() => setForm((f) => ({ ...f, option_type: "CE" }))}>Buy CE</button>
                  <button type="button" className={form.option_type === "PE" ? "active" : ""} style={{ flex: 1 }} onClick={() => setForm((f) => ({ ...f, option_type: "PE" }))}>Buy PE</button>
                </div>
                <label>Strike
                  <select value={form.strike} onChange={(e) => setForm((f) => ({ ...f, strike: e.target.value }))}>
                    <option value="">Auto (nearest ₹150 premium)</option>
                    {s.chain.map((c) => <option key={c.strike} value={c.strike}>{c.strike}{c.strike === s.atm ? " (ATM)" : ""}</option>)}
                  </select>
                </label>
                <div className="form-grid" style={{ gridTemplateColumns: "1fr 1fr 1fr" }}>
                  <label>Lots<input type="number" min="1" value={form.lots} onChange={(e) => setForm((f) => ({ ...f, lots: e.target.value }))} /></label>
                  <label>Target %<input type="number" min="1" value={form.tp_pct} onChange={(e) => setForm((f) => ({ ...f, tp_pct: e.target.value }))} /></label>
                  <label>Stop %<input type="number" min="1" value={form.sl_pct} onChange={(e) => setForm((f) => ({ ...f, sl_pct: e.target.value }))} /></label>
                </div>
                <div className="form-actions" style={{ marginTop: 10 }}>
                  <button className="btn btn-primary" style={{ width: "100%" }} disabled={busy || !s.can_trade}>
                    {s.can_trade ? (busy ? "Placing…" : `Buy ${form.option_type} · ${s.index}`) : "Desk closed"}
                  </button>
                </div>
                {!s.can_trade && <p className="hint" style={{ marginTop: 8 }}>Trading opens 09:15–15:20 on trading days. The desk still shows the last session so you can study it.</p>}
              </form>
            </section>

            {live && (
              <section className="panel">
                <div className="panel-head"><h2>NSE live chain</h2>
                  {live.available
                    ? <span className="badge badge-live">NSE LIVE · {live.fetched_at}</span>
                    : <span className="badge badge-closed">unavailable</span>}
                </div>
                {live.available ? (
                  <>
                    <table className="table">
                      <thead><tr><th className="num">CE LTP</th><th className="num">Strike</th><th className="num">PE LTP</th></tr></thead>
                      <tbody>
                        {live.rows.map((r) => (
                          <tr key={r.strike} style={{ background: Math.abs(r.strike - live.spot) < 50 ? "var(--panel-2)" : undefined, cursor: "pointer" }}
                              onClick={() => setForm((f) => ({ ...f, strike: String(r.strike) }))}>
                            <td className="num" style={{ color: "var(--profit)" }}>{r.ce != null ? num(r.ce, 1) : "–"}</td>
                            <td className="num" style={{ fontWeight: 700 }}>{r.strike}</td>
                            <td className="num" style={{ color: "var(--loss)" }}>{r.pe != null ? num(r.pe, 1) : "–"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="hint" style={{ marginTop: 8 }}>Real traded premiums · underlying {num(live.spot, 2)} · exp {live.expiry}</p>
                  </>
                ) : <p className="hint" style={{ margin: 0 }}>{live.reason}</p>}
              </section>
            )}

            <section className="panel">
              <div className="panel-head"><h2>Chain · {s.expiry}</h2><span className="panel-sub" style={{ margin: 0 }}>model</span></div>
              <table className="table">
                <thead><tr><th className="num">CE</th><th className="num">Strike</th><th className="num">PE</th></tr></thead>
                <tbody>
                  {s.chain.map((c) => (
                    <tr key={c.strike} style={{ background: c.strike === s.atm ? "var(--panel-2)" : undefined, cursor: "pointer" }}
                        onClick={() => setForm((f) => ({ ...f, strike: String(c.strike) }))}>
                      <td className="num" style={{ color: "var(--profit)" }}>{num(c.ce, 1)}</td>
                      <td className="num" style={{ fontWeight: 700 }}>{c.strike}{c.strike === s.atm ? " •" : ""}</td>
                      <td className="num" style={{ color: "var(--loss)" }}>{num(c.pe, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
