import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { inr, num } from "../format.js";
import LineChart from "../components/LineChart.jsx";

function Tile({ label, value, tone, sub }) {
  return (
    <div className="tile">
      <div className="tile-label">{label}</div>
      <div className={`tile-value ${tone || ""}`}>{value}</div>
      {sub && <div className="tile-sub">{sub}</div>}
    </div>
  );
}

// ISO date N calendar days ago (local).
function daysAgo(n) {
  const d = new Date(); d.setDate(d.getDate() - n);
  return d.toISOString().slice(0, 10);
}

export default function Backtest() {
  const [variants, setVariants] = useState([]);
  const [vid, setVid] = useState("");
  const [start, setStart] = useState(daysAgo(45));
  const [end, setEnd] = useState(daysAgo(0));
  const [summary, setSummary] = useState(null);
  const [trades, setTrades] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/options/variants").then((v) => {
      setVariants(v);
      if (v.length) setVid(String(v[0].id));
    }).catch((e) => setError(e.message));
  }, []);

  const variant = variants.find((v) => String(v.id) === vid);

  async function run(e) {
    e.preventDefault();
    if (!vid) return;
    setBusy(true); setError(""); setSummary(null);
    try {
      const s = await api(`/api/options/variants/${vid}/backtest`, {
        method: "POST", body: { start, end },
      });
      setSummary(s);
      const t = await api(`/api/options/variants/${vid}/trades?limit=500`);
      setTrades(t);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const equity = useMemo(
    () => (summary ? summary.equity_curve.map((p, i) => ({ x: i, y: p.booked })) : []),
    [summary]
  );
  // running cumulative equity (the summary curve is per-day booked; accumulate it)
  const cumEquity = useMemo(() => {
    if (!summary) return [];
    let run = 0;
    return summary.equity_curve.map((p, i) => { run += p.booked; return { x: i, y: Math.round(run) }; });
  }, [summary]);

  return (
    <div className="rise">
      <div className="page-head"><h1>Backtest</h1>
        <p>Replay a strategy variant over a date range with realistic fills and Indian charges. Results persist, so they feed every analytics page and the Time Machine.</p>
      </div>

      <section className="panel">
        <div className="panel-head"><h2>Setup</h2></div>
        {error && <div className="alert alert-error">{error}</div>}
        {variants.length === 0 ? (
          <p className="muted">No variants yet. Create one on the <Link to="/nifty">Nifty</Link> or <Link to="/sensex">Sensex</Link> desk first.</p>
        ) : (
          <form onSubmit={run}>
            <div className="form-grid">
              <label>Variant
                <select value={vid} onChange={(e) => setVid(e.target.value)}>
                  {variants.map((v) => <option key={v.id} value={v.id}>{v.name} · {v.index} · {v.lots} lot{v.lots !== 1 ? "s" : ""}</option>)}
                </select>
              </label>
              <label>From
                <input type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
              </label>
              <label>To
                <input type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
              </label>
            </div>
            {variant && (
              <div className="strategy-desc">
                Strategy <strong>{variant.strategy_key}</strong> · mode <span className={`badge badge-${variant.mode === "live" ? "live" : "closed"}`}>{variant.mode}</span>
                {" "}· re-running replaces any stored results in this window (no duplicates).
              </div>
            )}
            <div className="form-actions">
              <button className="btn btn-primary" disabled={busy}>{busy ? "Running…" : "Run backtest"}</button>
            </div>
          </form>
        )}
      </section>

      {summary && (
        <>
          <div className="tile-row">
            <Tile label="Booked P&L" value={inr(summary.booked_pnl)} tone={summary.booked_pnl >= 0 ? "pos" : "neg"} sub="net of charges" />
            <Tile label="Trades" value={summary.total_trades} sub={`${summary.trading_days} trading days`} />
            <Tile label="Win rate" value={`${summary.win_rate}%`} tone={summary.win_rate >= 50 ? "pos" : ""} sub={`${summary.wins} wins`} />
            <Tile label="Avg / day" value={inr(summary.trading_days ? summary.booked_pnl / summary.trading_days : 0)} tone={summary.booked_pnl >= 0 ? "pos" : "neg"} />
          </div>

          <section className="panel">
            <div className="panel-head"><h2>Equity curve</h2><span className="panel-sub" style={{ margin: 0 }}>{summary.start} → {summary.end}</span></div>
            <LineChart data={cumEquity} height={240} color={summary.booked_pnl >= 0 ? "var(--profit)" : "var(--loss)"} />
          </section>

          <section className="panel">
            <div className="panel-head"><h2>Daily P&L</h2></div>
            <LineChart data={equity} height={160} color="var(--brand)" />
            <p className="hint" style={{ marginTop: 8 }}>Each point is one session's booked result.</p>
          </section>

          <section className="panel">
            <div className="panel-head"><h2>Trade log</h2><span className="panel-sub" style={{ margin: 0 }}>{trades.length} trades</span></div>
            {trades.length === 0 ? <p className="muted">No trades in this window.</p> : (
              <div className="table-scroll" style={{ maxHeight: 460, overflowY: "auto" }}>
                <table className="table">
                  <thead><tr>
                    <th>Date</th><th>Type</th><th className="num">Strike</th>
                    <th className="num">Entry</th><th className="num">Exit</th>
                    <th className="num">Net P&L</th><th>Exit</th><th></th>
                  </tr></thead>
                  <tbody>
                    {trades.map((t) => (
                      <tr key={t.id}>
                        <td>{t.session_date}</td>
                        <td><span className={`badge badge-${t.option_type.toLowerCase()}`}>{t.option_type}</span></td>
                        <td className="num">{t.strike}</td>
                        <td className="num">{num(t.entry_premium, 2)}</td>
                        <td className="num">{t.exit_premium != null ? num(t.exit_premium, 2) : "—"}</td>
                        <td className={`num ${t.net_pnl >= 0 ? "pos" : "neg"}`}>{inr(t.net_pnl)}</td>
                        <td><span className="badge badge-closed">{t.exit_reason || "—"}</span></td>
                        <td><Link className="btn btn-small" to={`/time-machine?variant_id=${vid}&date=${t.session_date}`}>Replay</Link></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
