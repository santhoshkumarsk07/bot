import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { inr, inrCompact, num, useCountUp } from "../format.js";
import Particles from "../components/Particles.jsx";
import Gauge from "../components/Gauge.jsx";
import Sparkline from "../components/Sparkline.jsx";
import TVChart from "../components/TVChart.jsx";
import PremiumPathChart from "../components/PremiumPathChart.jsx";
import ExpandableChart from "../components/ExpandableChart.jsx";

function istNow() {
  const n = new Date();
  return new Date(n.getTime() + n.getTimezoneOffset() * 60000 + 5.5 * 3600000);
}
function dayProgress(d) {
  const mins = d.getHours() * 60 + d.getMinutes();
  return Math.max(0, Math.min(1, (mins - 555) / (930 - 555)));
}

function Tile({ label, value, tone, sub, onClick }) {
  return (
    <div className="tile" style={{ cursor: onClick ? "pointer" : "default" }} onClick={onClick}>
      <div className="tile-label">{label}</div>
      <div className={`tile-value ${tone || ""}`}>{value}</div>
      {sub && <div className="tile-sub">{sub}</div>}
    </div>
  );
}

export default function CockpitDashboard() {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [now, setNow] = useState(istNow());
  const [burst, setBurst] = useState(null);
  const [drawer, setDrawer] = useState(null);
  const [aiOpen, setAiOpen] = useState(false);
  const [aiMsgs, setAiMsgs] = useState([
    { who: "ai", text: "Hi — ask me about your book: overall P&L, best/worst strategy, weekday, regime, time of day, or CE vs PE. Open the AI Analyst page for a full review." },
  ]);
  const [aiInput, setAiInput] = useState("");
  const [aiBusy, setAiBusy] = useState(false);
  const [heroSym, setHeroSym] = useState("NIFTY");
  const [heroIv, setHeroIv] = useState("5m");
  const [tradePx, setTradePx] = useState(null);

  function openTrade(t) {
    if (!t.id) return;
    setDrawer({ title: `${t.option_type} ${t.index} ${t.strike}`, type: "trade", trade: t });
    setTradePx({ loading: true });
    api(`/api/options/trades/${t.id}/premium`)
      .then((d) => setTradePx({ data: d }))
      .catch((e) => setTradePx({ error: e.message }));
  }

  const total = useCountUp(d?.total_pnl ?? 0);

  useEffect(() => {
    api("/api/options/dashboard")
      .then((data) => {
        setD(data);
        setBurst({ id: Date.now(), type: data.today_pnl >= 0 ? "profit" : "loss" });
      })
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    const t = setInterval(() => setNow(istNow()), 1000);
    return () => clearInterval(t);
  }, []);

  const prog = dayProgress(now);
  const hh = String(now.getHours()).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");
  const ss = String(now.getSeconds()).padStart(2, "0");

  const cepe = useMemo(() => {
    if (!d) return { ceW: 50, peW: 50 };
    const a = Math.abs(d.ce_pnl), b = Math.abs(d.pe_pnl), s = a + b || 1;
    return { ceW: (a / s) * 100, peW: (b / s) * 100 };
  }, [d]);

  if (error) return <div className="alert alert-error">{error}</div>;
  if (!d) return <div className="muted">Loading cockpit…</div>;

  const up = d.total_pnl >= 0;
  const maxHour = Math.max(1, ...d.pnl_by_hour.map((h) => Math.abs(h.pnl)));

  async function sendAi() {
    const q = aiInput.trim();
    if (!q || aiBusy) return;
    setAiInput("");
    setAiMsgs((m) => [...m, { who: "me", text: q }]);
    setAiBusy(true);
    try {
      const r = await api("/api/options/ai/chat", { method: "POST", body: { message: q } });
      setAiMsgs((m) => [...m, { who: "ai", text: r.reply }]);
    } catch (e) {
      setAiMsgs((m) => [...m, { who: "ai", text: `Couldn't answer: ${e.message}` }]);
    } finally {
      setAiBusy(false);
    }
  }

  return (
    <div className="rise">
      <Particles burst={burst} />

      {/* Header band: P&L pill + clock */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 20, marginBottom: 18, flexWrap: "wrap" }}>
        <div className={`pnl-pill ${up ? "up" : "down"}`}>
          <span className="cap">Paper · all strategies</span>
          <span className={`big ${up ? "pos" : "neg"}`}>{inr(total, { sign: up })}</span>
          <span className="subs">
            <span>Booked <b className={up ? "pos" : "neg"}>{inrCompact(d.booked_pnl)}</b></span>
            <span>Today <b className={d.today_pnl >= 0 ? "pos" : "neg"}>{inrCompact(d.today_pnl)}</b></span>
            <span>Open <b>{d.open_positions}</b></span>
          </span>
        </div>
        <div className="clock-big">
          <div className="time">{hh}:{mm}<span className="dim" style={{ fontSize: 22 }}>:{ss}</span>
            <span className="daybadge">{String(now.getDate()).padStart(2, "0")}</span>
          </div>
          <div className="dayprog"><div style={{ width: `${prog * 100}%` }} /></div>
        </div>
      </div>

      <div className="dash-grid">
        {/* LEFT */}
        <div>
          {d.indices.map((ix) => (
            <div className="idx-card" key={ix.index}>
              <div>
                <div style={{ fontWeight: 700 }}>{ix.index}</div>
                <div className={ix.change_pct >= 0 ? "pos" : "neg"} style={{ fontSize: 12 }}>
                  {ix.change_pct >= 0 ? "+" : ""}{ix.change_pct}%
                </div>
              </div>
              <Sparkline data={ix.sparkline} />
              <div className="px">{num(ix.spot, 0)}</div>
            </div>
          ))}

          <div className="panel">
            <div className="panel-head"><h2>Strategy variants</h2><span className="badge badge-paper">{d.variants.length}</span></div>
            {d.variants.map((v) => (
              <div className="pos-row" key={v.id} style={{ cursor: "pointer" }}
                   onClick={() => setDrawer({ title: v.name, type: "variant", variant: v })}>
                <div style={{ flex: 1 }}>
                  <div style={{ fontWeight: 600, fontSize: 13 }}>{v.name}</div>
                  <div className="muted" style={{ fontSize: 11 }}>{v.index} · {v.trades} trades · {v.win_rate}% win</div>
                </div>
                <div className={`num ${v.booked >= 0 ? "pos" : "neg"}`} style={{ fontWeight: 700 }}>{inrCompact(v.booked)}</div>
              </div>
            ))}
          </div>

          <div className="panel">
            <div className="panel-head"><h2>Open positions</h2></div>
            {d.open_positions === 0
              ? <p className="muted" style={{ fontSize: 13 }}>No open positions — all booked.</p>
              : <p className="muted">{d.open_positions} open</p>}
          </div>
        </div>

        {/* CENTER */}
        <div>
          <div className="panel" style={{ padding: 0, overflow: "hidden" }}>
            <div className="panel-head" style={{ padding: "12px 14px 0", flexWrap: "wrap", gap: 10 }}>
              <h2 style={{ margin: 0 }}>{heroSym} · live chart</h2>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <select value={heroSym} onChange={(e) => setHeroSym(e.target.value)}>
                  <option value="NIFTY">Nifty</option>
                  <option value="SENSEX">Sensex</option>
                  <option value="BANKNIFTY">Bank Nifty</option>
                </select>
                <div className="seg">
                  {["5m", "15m", "1h", "1d"].map((iv) => (
                    <button key={iv} className={heroIv === iv ? "active" : ""} onClick={() => setHeroIv(iv)}>{iv}</button>
                  ))}
                </div>
              </div>
            </div>
            <div style={{ padding: "6px 10px 10px" }}>
              <ExpandableChart label={`${heroSym} · ${heroIv}`} inlineHeight={300}
                render={(h) => <TVChart symbol={heroSym} interval={heroIv} height={h} />} />
            </div>
          </div>

          <div className="panel" style={{ marginTop: 16 }}>
            <div className="panel-head"><h2>P&L booked per hour</h2>
              <span className="panel-sub" style={{ margin: 0 }}>net of charges · by entry hour</span>
            </div>
            <div className="hour-strip">
              {d.pnl_by_hour.map((h) => {
                const hgt = Math.max(h.pnl ? 3 : 0, (Math.abs(h.pnl) / maxHour) * 78);
                return (
                  <div className="hour-col" key={h.hour}>
                    <div className={`hour-val ${h.pnl >= 0 ? "pos" : "neg"}`}>{h.pnl ? inrCompact(h.pnl) : "–"}</div>
                    <div className="bar" style={{ height: hgt, background: h.pnl >= 0 ? "var(--profit)" : "var(--loss)" }} title={inr(h.pnl)} />
                    <div className="lbl">{h.hour}:00</div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="panel">
            <div className="panel-head"><h2>Top booked trades</h2></div>
            <table className="table">
              <thead><tr><th>Date</th><th>Contract</th><th>Reason</th><th className="num">Net</th></tr></thead>
              <tbody>
                {d.top_trades.map((t, i) => (
                  <tr key={i} style={{ cursor: "pointer" }} onClick={() => openTrade(t)} title="View entry/exit & premium path">
                    <td className="muted">{t.session_date}</td>
                    <td><span className={`badge badge-${t.option_type.toLowerCase()}`}>{t.option_type}</span> {t.index} {t.strike}</td>
                    <td className="muted" style={{ fontSize: 12 }}>{t.exit_reason}</td>
                    <td className={`num ${t.net_pnl >= 0 ? "pos" : "neg"}`}>{inr(t.net_pnl)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* RIGHT */}
        <div>
          <div className="panel">
            <div className="panel-head"><h2>CE vs PE</h2></div>
            <div className="cepe-bars">
              <div className="cepe-bar" style={{ width: `${Math.max(12, cepe.ceW)}%`, background: "var(--warn)" }}>
                CE {d.ce_count} · {inrCompact(d.ce_pnl)}
              </div>
              <div className="cepe-bar" style={{ width: `${Math.max(12, cepe.peW)}%`, background: "var(--loss)" }}>
                PE {d.pe_count} · {inrCompact(d.pe_pnl)}
              </div>
            </div>
          </div>

          <div className="tile-row" style={{ gridTemplateColumns: "1fr 1fr" }}>
            <Tile label="Win rate" value={`${d.win_rate}%`} />
            <Tile label="Profit factor" value={d.profit_factor} tone={d.profit_factor >= 1 ? "pos" : "neg"} />
            <Tile label="Avg win" value={inrCompact(d.avg_win)} tone="pos" />
            <Tile label="Avg loss" value={inrCompact(d.avg_loss)} tone="neg" />
            <Tile label="Peak" value={inrCompact(d.peak)} />
            <Tile label="Drawdown" value={inrCompact(d.drawdown)} tone="neg" />
            <Tile label="Trades" value={d.trades} onClick={() => setDrawer({ title: "Top trades", type: "trades" })} />
            <Tile label="Wins / Losses" value={`${d.wins}/${d.losses}`} />
          </div>

          <div className="panel">
            <div className="panel-head"><h2>Today's win rate</h2></div>
            <Gauge value={d.win_rate} label="win rate" color={d.win_rate >= 40 ? "var(--profit)" : "var(--warn)"} />
          </div>

          <div className="panel">
            <div className="panel-head"><h2>AI note</h2></div>
            <p className="muted" style={{ fontSize: 13, margin: 0 }}>
              {up ? "Net positive on the book." : "Book is underwater"} with a {d.win_rate}% win rate and profit factor {d.profit_factor}.
              {d.win_rate < 40 ? " Low win rate is normal for options buying — the edge is in big winners vs many small stops." : ""}
            </p>
          </div>
        </div>
      </div>

      {/* Right drawer */}
      {drawer && (
        <>
          <div className="drawer-scrim" onClick={() => setDrawer(null)} />
          <div className="drawer">
            <div className="panel-head">
              <h2>{drawer.title}</h2>
              <button className="icon-btn" onClick={() => setDrawer(null)}>✕</button>
            </div>
            {drawer.type === "trades" && (
              <table className="table">
                <thead><tr><th>Date</th><th>Contract</th><th className="num">Net</th></tr></thead>
                <tbody>{d.top_trades.map((t, i) => (
                  <tr key={i} style={{ cursor: "pointer" }} onClick={() => openTrade(t)}>
                    <td>{t.session_date}</td>
                    <td>{t.option_type} {t.index} {t.strike}</td>
                    <td className={`num ${t.net_pnl >= 0 ? "pos" : "neg"}`}>{inr(t.net_pnl)}</td></tr>
                ))}</tbody>
              </table>
            )}
            {drawer.type === "trade" && (
              <div>
                <div className="tile-row" style={{ gridTemplateColumns: "1fr 1fr", marginBottom: 12 }}>
                  <Tile label="Entry premium" value={`₹${num(drawer.trade.entry_premium, 2)}`} />
                  <Tile label="Exit premium" value={drawer.trade.exit_premium != null ? `₹${num(drawer.trade.exit_premium, 2)}` : "—"} />
                  <Tile label="Net P&L" value={inr(drawer.trade.net_pnl)} tone={drawer.trade.net_pnl >= 0 ? "pos" : "neg"} />
                  <Tile label="Exit" value={drawer.trade.exit_reason || "—"} />
                </div>
                <div className="panel-sub" style={{ margin: "0 0 6px" }}>Premium path · {drawer.trade.session_date}</div>
                {tradePx?.loading && <p className="muted">Loading premium path…</p>}
                {tradePx?.error && <div className="alert alert-error">{tradePx.error}</div>}
                {tradePx?.data && <ExpandableChart label={`Premium path · ${drawer.trade.option_type} ${drawer.trade.strike}`} inlineHeight={240}
                  render={(h) => <PremiumPathChart data={tradePx.data} height={h} />} />}
                <p className="hint" style={{ marginTop: 8 }}>IN = entry, OUT = exit · dashed lines are the target (TP) and stop (SL).</p>
              </div>
            )}
            {drawer.type === "variant" && (
              <div>
                <div className="tile-row" style={{ gridTemplateColumns: "1fr 1fr" }}>
                  <Tile label="Booked" value={inrCompact(drawer.variant.booked)} tone={drawer.variant.booked >= 0 ? "pos" : "neg"} />
                  <Tile label="Trades" value={drawer.variant.trades} />
                  <Tile label="Win rate" value={`${drawer.variant.win_rate}%`} />
                  <Tile label="Mode" value={drawer.variant.mode} />
                </div>
                <p className="muted" style={{ fontSize: 13 }}>{drawer.variant.index} · {drawer.variant.family} · {drawer.variant.lots} lot</p>
              </div>
            )}
          </div>
        </>
      )}

      {/* AI chat */}
      <button className="ai-fab" onClick={() => setAiOpen((v) => !v)} title="Ask AI">✦</button>
      {aiOpen && (
        <div className="ai-panel">
          <div className="panel-head" style={{ padding: 12, margin: 0, borderBottom: "1px solid var(--border)" }}>
            <h2>AI desk</h2><button className="icon-btn" onClick={() => setAiOpen(false)}>✕</button>
          </div>
          <div className="ai-msgs">
            {aiMsgs.map((m, i) => <div key={i} className={`ai-msg ${m.who}`}>{m.text}</div>)}
          </div>
          <div style={{ display: "flex", gap: 8, padding: 12, borderTop: "1px solid var(--border)" }}>
            <input value={aiInput} onChange={(e) => setAiInput(e.target.value)}
                   onKeyDown={(e) => e.key === "Enter" && sendAi()} placeholder="Ask about today…" style={{ flex: 1 }} />
            <button className="btn btn-primary" onClick={sendAi}>Send</button>
          </div>
        </div>
      )}
    </div>
  );
}
