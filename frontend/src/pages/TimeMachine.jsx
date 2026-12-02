import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { inr, num } from "../format.js";

const REGIME_LABEL = {
  trend_up: "Trend up", trend_down: "Trend down", sideways: "Sideways",
  gap_up: "Gap up", gap_down: "Gap down", wild: "Wild", mild_drift: "Mild drift",
};
const OPT_COLOR = { CE: "#22c55e", PE: "#f43f5e" };
const EVENT_COLOR = { entry: "#38bdf8", peak: "#f59e0b", exit: "#a78bfa" };

// ---- intraday replay chart: index candles + premium line + markers + playhead ----
function ReplayChart({ bars, positions, cursor, onScrub }) {
  if (!bars || bars.length < 2) return null;
  const width = 980, height = 380;
  const pad = { top: 14, right: 64, bottom: 24, left: 56 };
  const innerW = width - pad.left - pad.right;
  const priceH = height - pad.top - pad.bottom;
  const n = bars.length;

  const highs = bars.map((b) => b.h), lows = bars.map((b) => b.l);
  let maxP = Math.max(...highs), minP = Math.min(...lows);
  const padP = (maxP - minP) * 0.08 || 1; maxP += padP; minP -= padP;

  const slot = innerW / n;
  const bw = Math.max(1, Math.min(slot * 0.6, 9));
  const x = (i) => pad.left + slot * i + slot / 2;
  const yP = (p) => pad.top + priceH - ((p - minP) / (maxP - minP || 1)) * priceH;

  // premium axis (right) across all positions this day
  const allPrem = positions.flatMap((p) => p.premium_series);
  let maxPr = Math.max(1, ...allPrem), minPr = Math.min(...allPrem, 0);
  const yPr = (p) => pad.top + priceH - ((p - minPr) / (maxPr - minPr || 1)) * priceH;

  const ticks = 4;
  const priceTicks = Array.from({ length: ticks + 1 }, (_, i) => {
    const p = minP + ((maxP - minP) / ticks) * i; return { p, y: yP(p) };
  });
  const premTicks = Array.from({ length: ticks + 1 }, (_, i) => {
    const p = minPr + ((maxPr - minPr) / ticks) * i; return { p, y: yPr(p) };
  });
  const labelEvery = Math.max(1, Math.floor(n / 7));

  function premPath(series, upto) {
    return series.slice(0, upto + 1)
      .map((v, i) => `${i === 0 ? "M" : "L"} ${x(i).toFixed(1)} ${yPr(v).toFixed(1)}`).join(" ");
  }

  function handle(e) {
    const rect = e.currentTarget.getBoundingClientRect();
    const rel = (e.clientX - rect.left) / rect.width * width;
    const i = Math.round((rel - pad.left - slot / 2) / slot);
    onScrub(Math.max(0, Math.min(n - 1, i)));
  }

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="chart" preserveAspectRatio="xMidYMid meet"
         onClick={handle} style={{ cursor: "crosshair" }} role="img" aria-label="session replay chart">
      {priceTicks.map((t, i) => (
        <g key={`p${i}`}>
          <line x1={pad.left} x2={width - pad.right} y1={t.y} y2={t.y} className="grid-line" />
          <text x={pad.left - 8} y={t.y + 4} className="axis-label" textAnchor="end">
            {Math.round(t.p).toLocaleString("en-IN")}
          </text>
        </g>
      ))}
      {premTicks.map((t, i) => (
        <text key={`pr${i}`} x={width - pad.right + 6} y={t.y + 4} className="axis-label"
              style={{ fill: "var(--text-lo)" }}>₹{Math.round(t.p)}</text>
      ))}

      {/* future region dimmed */}
      <rect x={x(cursor)} y={pad.top} width={Math.max(0, width - pad.right - x(cursor))}
            height={priceH} fill="var(--bg-0, #000)" opacity="0.28" />

      {/* candles */}
      {bars.map((d, i) => {
        const up = d.c >= d.o; const cls = up ? "candle-up" : "candle-down";
        const yO = yP(d.o), yC = yP(d.c);
        return (
          <g key={`c${i}`} className={cls} opacity={i <= cursor ? 1 : 0.5}>
            <line x1={x(i)} x2={x(i)} y1={yP(d.h)} y2={yP(d.l)} strokeWidth="1" />
            <rect x={x(i) - bw / 2} y={Math.min(yO, yC)} width={bw} height={Math.max(1, Math.abs(yC - yO))} />
          </g>
        );
      })}

      {/* premium lines (revealed up to cursor) */}
      {positions.map((p, pi) => (
        <path key={`pl${pi}`} d={premPath(p.premium_series, cursor)} fill="none"
              stroke={OPT_COLOR[p.option_type]} strokeWidth="2" opacity="0.95" />
      ))}

      {/* entry / exit markers */}
      {positions.map((p, pi) => (
        <g key={`m${pi}`}>
          {p.entry_bar <= cursor && (
            <g>
              <circle cx={x(p.entry_bar)} cy={yPr(p.entry_premium)} r="5"
                      fill={OPT_COLOR[p.option_type]} stroke="#fff" strokeWidth="1.5" />
            </g>
          )}
          {p.exit_bar <= cursor && p.exit_premium != null && (
            <rect x={x(p.exit_bar) - 4} y={yPr(p.exit_premium) - 4} width="8" height="8"
                  fill="none" stroke={OPT_COLOR[p.option_type]} strokeWidth="2" transform={`rotate(45 ${x(p.exit_bar)} ${yPr(p.exit_premium)})`} />
          )}
        </g>
      ))}

      {/* playhead */}
      <line x1={x(cursor)} x2={x(cursor)} y1={pad.top} y2={pad.top + priceH}
            stroke="var(--brand)" strokeWidth="1.5" strokeDasharray="3 3" />
      <circle cx={x(cursor)} cy={pad.top} r="3.5" fill="var(--brand)" />

      {bars.map((d, i) => i % labelEvery === 0 ? (
        <text key={`x${i}`} x={x(i)} y={height - 6} className="axis-label" textAnchor="middle">{d.label}</text>
      ) : null)}
    </svg>
  );
}

export default function TimeMachine() {
  const [sessions, setSessions] = useState([]);
  const [sel, setSel] = useState(null);           // {variant_id, date}
  const [rp, setRp] = useState(null);
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");
  const timer = useRef(null);
  const [params] = useSearchParams();

  useEffect(() => {
    api("/api/options/replay/sessions").then((s) => {
      setSessions(s);
      if (!s.length) return;
      const qv = params.get("variant_id"), qd = params.get("date");
      const match = qv && qd && s.find((x) => String(x.variant_id) === qv && x.date === qd);
      setSel(match ? { variant_id: match.variant_id, date: match.date }
                   : { variant_id: s[0].variant_id, date: s[0].date });
    }).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!sel) return;
    setPlaying(false); setRp(null);
    api(`/api/options/replay?variant_id=${sel.variant_id}&date=${sel.date}`)
      .then((d) => { setRp(d); setCursor(0); }).catch((e) => setError(e.message));
  }, [sel]);

  useEffect(() => {
    clearInterval(timer.current);
    if (playing && rp) {
      timer.current = setInterval(() => {
        setCursor((c) => {
          if (c >= rp.bars.length - 1) { setPlaying(false); return c; }
          return c + 1;
        });
      }, 90);
    }
    return () => clearInterval(timer.current);
  }, [playing, rp]);

  if (error) return <div className="alert alert-error">{error}</div>;

  const frame = rp ? rp.frames[cursor] : null;
  const revealed = rp ? rp.events.filter((e) => e.bar <= cursor) : [];
  const latest = revealed[revealed.length - 1];

  return (
    <div className="rise">
      <div className="page-head"><h1>Time Machine</h1>
        <p>Replay any session minute by minute — watch the strategy enter, hold and exit, with the reasoning at each step. Every bar is reconstructed from the stored trades and the same price model the engine ran.</p>
      </div>

      <div className="dash-grid" style={{ gridTemplateColumns: "260px 1fr" }}>
        {/* session picker */}
        <section className="panel" style={{ maxHeight: 620, overflowY: "auto" }}>
          <div className="panel-head"><h2>Sessions</h2></div>
          {sessions.length === 0 && <p className="muted">No backtested sessions yet. Run a backtest first.</p>}
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {sessions.map((s) => {
              const on = sel && sel.variant_id === s.variant_id && sel.date === s.date;
              return (
                <button key={`${s.variant_id}-${s.date}`} onClick={() => setSel({ variant_id: s.variant_id, date: s.date })}
                  className="replay-session" style={{
                    textAlign: "left", padding: "9px 11px", borderRadius: 10, cursor: "pointer",
                    border: `1px solid ${on ? "var(--brand)" : "var(--border)"}`,
                    background: on ? "var(--brand-soft, rgba(99,102,241,.12))" : "var(--panel-2)",
                  }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, fontWeight: 600 }}>
                    <span>{s.date}</span>
                    <span className={s.day_pnl >= 0 ? "pos" : "neg"} style={{ fontFamily: "var(--font-mono)" }}>{inr(s.day_pnl)}</span>
                  </div>
                  <div style={{ fontSize: 11, color: "var(--text-lo)", marginTop: 2 }}>
                    {s.variant_name} · {s.index} · {s.trades} trade{s.trades !== 1 ? "s" : ""}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* replay stage */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {!rp ? <section className="panel"><p className="muted">Loading session…</p></section> : (
            <>
              <section className="panel">
                <div className="panel-head" style={{ alignItems: "center" }}>
                  <div>
                    <h2 style={{ margin: 0 }}>{rp.variant.name} — {rp.date}</h2>
                    <span className="panel-sub" style={{ display: "block", margin: "3px 0 0" }}>
                      {rp.weekday} · {rp.variant.index} · <span className="badge badge-closed">{REGIME_LABEL[rp.regime]}</span>
                      {"  "}spot {num(rp.spot_open, 0)} → {num(rp.spot_close, 0)}
                    </span>
                  </div>
                  <div className={`tile-value ${rp.day_pnl >= 0 ? "pos" : "neg"}`} style={{ fontSize: 22 }}>{inr(rp.day_pnl)}</div>
                </div>

                <ReplayChart bars={rp.bars} positions={rp.positions} cursor={cursor} onScrub={setCursor} />

                {/* transport */}
                <div style={{ display: "flex", alignItems: "center", gap: 14, marginTop: 10 }}>
                  <button className="btn btn-primary" style={{ minWidth: 92 }}
                    onClick={() => { if (cursor >= rp.bars.length - 1) setCursor(0); setPlaying((p) => !p); }}>
                    {playing ? "❚❚ Pause" : "▶ Play"}
                  </button>
                  <button className="btn" onClick={() => { setPlaying(false); setCursor(0); }}>⏮ Reset</button>
                  <input type="range" min="0" max={rp.bars.length - 1} value={cursor}
                    onChange={(e) => { setPlaying(false); setCursor(Number(e.target.value)); }}
                    style={{ flex: 1, accentColor: "var(--brand)" }} />
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 14, minWidth: 54, textAlign: "right" }}>
                    {rp.bars[cursor].label}
                  </span>
                </div>
              </section>

              {/* live state at the playhead */}
              <div className="tile-row" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
                <div className="tile"><div className="tile-label">Spot</div>
                  <div className="tile-value" style={{ fontSize: 20 }}>{num(frame.spot, 0)}</div>
                  <div className="tile-sub">at {frame.label}</div></div>
                <div className="tile"><div className="tile-label">Position</div>
                  {frame.position ? (<>
                    <div className="tile-value" style={{ fontSize: 17 }}>
                      <span className={`badge badge-${frame.position.option_type.toLowerCase()}`}>{frame.position.option_type}</span> {frame.position.strike}
                    </div>
                    <div className="tile-sub">premium ₹{num(frame.position.premium, 2)}</div>
                  </>) : (<><div className="tile-value" style={{ fontSize: 17 }}>Flat</div><div className="tile-sub">no open position</div></>)}
                </div>
                <div className="tile"><div className="tile-label">If exited now</div>
                  {frame.position ? (
                    <div className={`tile-value ${frame.position.unrealized_net >= 0 ? "pos" : "neg"}`} style={{ fontSize: 20 }}>{inr(frame.position.unrealized_net)}</div>
                  ) : <div className="tile-value" style={{ fontSize: 20 }}>—</div>}
                  <div className="tile-sub">net of charges</div></div>
                <div className="tile"><div className="tile-label">Booked so far</div>
                  <div className={`tile-value ${frame.realized_pnl >= 0 ? "pos" : "neg"}`} style={{ fontSize: 20 }}>{inr(frame.realized_pnl)}</div>
                  <div className="tile-sub">realized by {frame.label}</div></div>
              </div>

              {/* event narration */}
              <section className="panel">
                <div className="panel-head"><h2>What happened</h2>
                  {latest && <span className="panel-sub" style={{ margin: 0 }}>now at {rp.bars[cursor].label}</span>}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {rp.events.map((e, i) => {
                    const seen = e.bar <= cursor;
                    const active = latest && e === latest;
                    return (
                      <button key={i} onClick={() => { setPlaying(false); setCursor(e.bar); }}
                        style={{ display: "flex", gap: 12, alignItems: "flex-start", textAlign: "left", cursor: "pointer",
                          padding: "10px 12px", borderRadius: 10, border: "1px solid var(--border)",
                          opacity: seen ? 1 : 0.4,
                          background: active ? "var(--panel-2)" : "transparent",
                          borderColor: active ? EVENT_COLOR[e.kind] : "var(--border)" }}>
                        <span style={{ width: 8, height: 8, borderRadius: "50%", marginTop: 5, flexShrink: 0, background: EVENT_COLOR[e.kind] }} />
                        <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-lo)", minWidth: 44 }}>{e.label}</span>
                        <span style={{ fontSize: 13.5 }}>
                          {e.kind === "exit" && e.pnl != null && (
                            <span className={e.pnl >= 0 ? "pos" : "neg"} style={{ fontWeight: 700, marginRight: 6 }}>{inr(e.pnl)}</span>
                          )}
                          {e.text}
                        </span>
                      </button>
                    );
                  })}
                  {rp.events.length === 0 && <p className="muted">No trades fired this session.</p>}
                </div>
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
