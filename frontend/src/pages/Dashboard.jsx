import { useEffect, useState } from "react";
import { api } from "../api.js";
import { money } from "../useCatalog.js";
import LineChart from "../components/LineChart.jsx";

function Tile({ label, value, sub, tone }) {
  return (
    <div className="tile">
      <div className="tile-label">{label}</div>
      <div className={`tile-value ${tone || ""}`}>{value}</div>
      {sub && <div className="tile-sub">{sub}</div>}
    </div>
  );
}

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [positions, setPositions] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/dashboard/summary").then(setData).catch((e) => setError(e.message));
    api("/api/paper/positions").then(setPositions).catch(() => {});
  }, []);

  if (error) return <div className="alert alert-error">{error}</div>;
  if (!data) return <div className="muted">Loading dashboard…</div>;

  const pnlTone = data.total_pnl >= 0 ? "pos" : "neg";
  const curve = data.equity_curve.map((p, i) => ({ x: i, y: p.pnl }));

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Dashboard</h1>
          <p>Portfolio performance, positions and realized equity.</p>
        </div>
      </div>

      <div className="tile-row">
        <Tile label="Total P&L" value={money(data.total_pnl)} tone={pnlTone} sub="realized + open" />
        <Tile label="Realized" value={money(data.realized_pnl)} tone={data.realized_pnl >= 0 ? "pos" : "neg"} sub={`${data.closed_trades} closed`} />
        <Tile label="Unrealized" value={money(data.unrealized_pnl)} tone={data.unrealized_pnl >= 0 ? "pos" : "neg"} sub={`${data.open_positions} open`} />
        <Tile label="Win Rate" value={`${data.win_rate}%`} sub="closed trades" />
        <Tile label="Open Positions" value={data.open_positions} />
        <Tile label="Active Strategies" value={data.active_strategies} sub="live" />
      </div>

      <section className="panel">
        <div className="panel-head">
          <h2>Realized equity curve</h2>
          <span className="muted" style={{ fontSize: 12 }}>cumulative P&L</span>
        </div>
        {curve.length > 1 ? (
          <LineChart data={curve} height={240} />
        ) : (
          <p className="muted">Not enough closed trades to plot a curve yet.</p>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Open positions</h2>
          <span className="badge badge-open">{positions.length} live</span>
        </div>
        {positions.length === 0 ? (
          <p className="muted">No open positions.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Side</th>
                <th className="num">Qty</th>
                <th className="num">Entry</th>
                <th>Opened</th>
              </tr>
            </thead>
            <tbody>
              {positions.map((p) => (
                <tr key={p.id}>
                  <td style={{ fontWeight: 600 }}>{p.symbol}</td>
                  <td><span className={`badge badge-${p.side.toLowerCase()}`}>{p.side}</span></td>
                  <td className="num">{p.quantity}</td>
                  <td className="num">{p.entry_price}</td>
                  <td className="muted">{new Date(p.opened_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Recent trades</h2>
        </div>
        {data.recent_trades.length === 0 ? (
          <p className="muted">No trades yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Side</th>
                <th className="num">Qty</th>
                <th className="num">Entry</th>
                <th className="num">Exit</th>
                <th className="num">P&L</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {data.recent_trades.map((t) => (
                <tr key={t.id}>
                  <td style={{ fontWeight: 600 }}>{t.symbol}</td>
                  <td><span className={`badge badge-${t.side.toLowerCase()}`}>{t.side}</span></td>
                  <td className="num">{t.quantity}</td>
                  <td className="num">{t.entry_price}</td>
                  <td className="num">{t.exit_price ?? "—"}</td>
                  <td className={`num ${t.pnl >= 0 ? "pos" : "neg"}`}>{money(t.pnl)}</td>
                  <td><span className={`badge badge-${t.status.toLowerCase()}`}>{t.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
