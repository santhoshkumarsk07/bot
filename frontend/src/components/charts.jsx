import { inrCompact } from "../format.js";

// Radial clock: each time bucket is a bar radiating from centre; length/colour
// by P&L. Centre shows the total.
export function RadialClock({ buckets, total, size = 320 }) {
  const cx = size / 2, cy = size / 2;
  const inner = size * 0.18, maxLen = size * 0.28;
  const max = Math.max(1, ...buckets.map((b) => Math.abs(b.pnl)));
  const n = buckets.length;
  return (
    <svg viewBox={`0 0 ${size} ${size}`} style={{ width: "100%", maxWidth: 360, display: "block", margin: "0 auto" }}>
      <circle cx={cx} cy={cy} r={inner} fill="none" stroke="var(--border)" />
      {buckets.map((b, i) => {
        const ang = (i / n) * 2 * Math.PI - Math.PI / 2;
        const len = inner + (Math.abs(b.pnl) / max) * maxLen;
        const x1 = cx + inner * Math.cos(ang), y1 = cy + inner * Math.sin(ang);
        const x2 = cx + len * Math.cos(ang), y2 = cy + len * Math.sin(ang);
        const col = b.pnl >= 0 ? "var(--profit)" : "var(--loss)";
        return (
          <g key={i}>
            <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={col} strokeWidth="7" strokeLinecap="round"
                  style={{ filter: `drop-shadow(0 0 4px ${col})` }} />
            <text x={cx + (maxLen + inner + 14) * Math.cos(ang)} y={cy + (maxLen + inner + 14) * Math.sin(ang) + 3}
                  textAnchor="middle" className="axis-label" style={{ fontSize: 8 }}>{b.label}</text>
          </g>
        );
      })}
      <text x={cx} y={cy - 4} textAnchor="middle" className="num" style={{ fontSize: 20, fontWeight: 700, fill: total >= 0 ? "var(--profit)" : "var(--loss)" }}>
        {inrCompact(total)}
      </text>
      <text x={cx} y={cy + 14} textAnchor="middle" style={{ fontSize: 9, fill: "var(--text-lo)" }}>total</text>
    </svg>
  );
}

// Heatmap table: rows with cells coloured green/red by value.
export function HeatTable({ cols, rows, getCells }) {
  const all = rows.flatMap((r) => getCells(r));
  const max = Math.max(1, ...all.map((v) => Math.abs(v)));
  return (
    <div style={{ overflowX: "auto" }}>
      <table className="table" style={{ fontSize: 11 }}>
        <thead><tr><th></th>{cols.map((c) => <th key={c} className="num" style={{ fontSize: 9 }}>{c}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, ri) => (
            <tr key={ri}>
              <td style={{ fontWeight: 600 }}>{r.row || r.name}</td>
              {getCells(r).map((v, ci) => {
                const mag = Math.abs(v) / max;
                const bg = v === 0 ? "transparent" : (v > 0
                  ? `color-mix(in srgb, var(--profit) ${Math.round(mag * 70)}%, transparent)`
                  : `color-mix(in srgb, var(--loss) ${Math.round(mag * 70)}%, transparent)`);
                return <td key={ci} className="num" style={{ background: bg, fontSize: 10 }}>{v ? inrCompact(v) : "·"}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// Horizontal diverging bars: positive → right (green), negative → left (red).
export function DivergingBars({ data, height = 22 }) {
  const max = Math.max(1, ...data.map((d) => Math.abs(d.pnl)));
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {data.map((d) => {
        const w = (Math.abs(d.pnl) / max) * 50;
        const pos = d.pnl >= 0;
        return (
          <div key={d.label} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
            <span style={{ width: 64, color: "var(--text-lo)", textAlign: "right" }}>{d.label}</span>
            <div style={{ flex: 1, position: "relative", height }}>
              <div style={{ position: "absolute", left: "50%", top: 0, bottom: 0, width: 1, background: "var(--border-hi)" }} />
              <div style={{
                position: "absolute", top: 3, bottom: 3,
                [pos ? "left" : "right"]: "50%", width: `${w}%`,
                background: pos ? "var(--profit)" : "var(--loss)",
                borderRadius: pos ? "0 5px 5px 0" : "5px 0 0 5px",
              }} />
            </div>
            <span className={`num ${pos ? "pos" : "neg"}`} style={{ width: 72, textAlign: "right" }}>{inrCompact(d.pnl)}</span>
          </div>
        );
      })}
    </div>
  );
}

// Vertical bars (histogram / daily / monthly).
export function VBars({ data, height = 120, valueKey = "pnl", colored = true }) {
  const vals = data.map((d) => d[valueKey]);
  const max = Math.max(1, ...vals.map(Math.abs));
  return (
    <div style={{ display: "flex", gap: 4, alignItems: "stretch", height, overflowX: "auto" }}>
      {data.map((d, i) => {
        const v = d[valueKey];
        const h = (Math.abs(v) / max) * (height / 2 - 12);
        const pos = v >= 0;
        const col = colored ? (pos ? "var(--profit)" : "var(--loss)") : "var(--brand)";
        return (
          <div key={i} title={`${d.label}: ${v}`} style={{ flex: "1 0 10px", minWidth: 8, display: "flex", flexDirection: "column", justifyContent: "center" }}>
            <div style={{ display: "flex", flexDirection: "column", justifyContent: pos ? "flex-end" : "flex-start", height: "100%" }}>
              <div style={{ height: "50%", display: "flex", alignItems: "flex-end" }}>
                {pos && <div style={{ width: "100%", height: h, background: col, borderRadius: "4px 4px 0 0" }} />}
              </div>
              <div style={{ height: "50%", display: "flex", alignItems: "flex-start" }}>
                {!pos && <div style={{ width: "100%", height: h, background: col, borderRadius: "0 0 4px 4px" }} />}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

// Calendar heatmap: a dot per trading day, sized/coloured by P&L.
export function CalendarHeatmap({ data }) {
  const max = Math.max(1, ...data.map((d) => Math.abs(d.pnl)));
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
      {data.map((d) => {
        const mag = Math.abs(d.pnl) / max;
        const sz = 10 + mag * 16;
        const pos = d.pnl >= 0;
        return (
          <div key={d.date} title={`${d.date}: ${d.pnl}`}
               style={{ width: sz, height: sz, borderRadius: 4, alignSelf: "center",
                        background: pos ? "var(--profit)" : "var(--loss)",
                        opacity: 0.35 + mag * 0.65 }} />
        );
      })}
    </div>
  );
}

// Bubble scatter for Edge. points: {x,y,size,color,label}
export function Scatter({ points, xlabel, ylabel, height = 280 }) {
  const w = 720, pad = { l: 46, r: 16, t: 12, b: 34 };
  const xs = points.map((p) => p.x), ys = points.map((p) => p.y);
  const minX = Math.min(0, ...xs), maxX = Math.max(100, ...xs);
  let minY = Math.min(...ys, 0), maxY = Math.max(...ys, 0);
  if (minY === maxY) { minY -= 1; maxY += 1; }
  const X = (x) => pad.l + ((x - minX) / (maxX - minX || 1)) * (w - pad.l - pad.r);
  const Y = (y) => pad.t + (height - pad.t - pad.b) - ((y - minY) / (maxY - minY || 1)) * (height - pad.t - pad.b);
  const sizes = points.map((p) => p.size);
  const maxS = Math.max(1, ...sizes);
  return (
    <svg viewBox={`0 0 ${w} ${height}`} className="chart">
      {minY < 0 && maxY > 0 && <line x1={pad.l} x2={w - pad.r} y1={Y(0)} y2={Y(0)} className="zero-line" />}
      <line x1={pad.l} x2={pad.l} y1={pad.t} y2={height - pad.b} stroke="var(--border)" />
      {points.map((p, i) => (
        <g key={i}>
          <circle cx={X(p.x)} cy={Y(p.y)} r={6 + (p.size / maxS) * 18} fill={p.color} opacity="0.65" />
          <title>{p.label}: win {p.x}% · {p.y}/trade</title>
        </g>
      ))}
      <text x={(w) / 2} y={height - 6} textAnchor="middle" className="axis-label">{xlabel}</text>
      <text x={12} y={height / 2} className="axis-label" transform={`rotate(-90 12 ${height / 2})`} textAnchor="middle">{ylabel}</text>
    </svg>
  );
}
