/** Intraday option-premium path for one trade, with entry/exit markers and the
 *  target & stop levels. Inline SVG, theme-aware. Data from /trades/{id}/premium. */
export default function PremiumPathChart({ data, height = 240 }) {
  if (!data || !data.series || data.series.length < 2) return <p className="muted">No premium path.</p>;
  const s = data.series;
  const width = 560, pad = { top: 14, right: 54, bottom: 22, left: 10 };
  const innerW = width - pad.left - pad.right, innerH = height - pad.top - pad.bottom;
  const n = s.length;
  const vals = s.map((p) => p.premium).concat([data.target, data.stop].filter((v) => v != null));
  let max = Math.max(...vals), min = Math.min(...vals);
  const padV = (max - min) * 0.08 || 1; max += padV; min -= padV;
  const x = (i) => pad.left + (i / (n - 1)) * innerW;
  const y = (v) => pad.top + innerH - ((v - min) / (max - min || 1)) * innerH;
  const path = s.map((p, i) => `${i === 0 ? "M" : "L"} ${x(i).toFixed(1)} ${y(p.premium).toFixed(1)}`).join(" ");
  const ticks = Array.from({ length: 4 }, (_, i) => { const v = min + ((max - min) / 3) * i; return { v, yy: y(v) }; });
  const labelEvery = Math.max(1, Math.floor(n / 6));

  const level = (val, color, label) => val == null ? null : (
    <g>
      <line x1={pad.left} x2={width - pad.right} y1={y(val)} y2={y(val)} stroke={color} strokeWidth="1" strokeDasharray="4 3" opacity="0.7" />
      <text x={width - pad.right + 4} y={y(val) + 3} style={{ fill: color, fontSize: 10 }}>{label} {Math.round(val)}</text>
    </g>
  );
  const marker = (idx, color, tag) => {
    if (idx == null || !s[idx]) return null;
    const cx = x(idx), cy = y(s[idx].premium);
    return (<g><circle cx={cx} cy={cy} r="5" fill={color} stroke="#fff" strokeWidth="1.5" />
      <text x={cx} y={cy - 9} textAnchor="middle" style={{ fill: color, fontSize: 10, fontWeight: 700 }}>{tag}</text></g>);
  };

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="chart" preserveAspectRatio="xMidYMid meet" role="img" aria-label="premium path">
      {ticks.map((t, i) => (
        <g key={i}><line x1={pad.left} x2={width - pad.right} y1={t.yy} y2={t.yy} className="grid-line" />
          <text x={width - pad.right + 4} y={t.yy + 3} className="axis-label">₹{Math.round(t.v)}</text></g>
      ))}
      {level(data.target, "var(--profit)", "TP")}
      {level(data.stop, "var(--loss)", "SL")}
      <path d={path} fill="none" stroke="var(--brand)" strokeWidth="2" />
      {marker(data.entry_idx, "var(--profit)", "IN")}
      {marker(data.exit_idx, "var(--loss)", "OUT")}
      {s.map((p, i) => i % labelEvery === 0 ? (
        <text key={i} x={x(i)} y={height - 6} className="axis-label" textAnchor="middle">{p.t}</text>
      ) : null)}
    </svg>
  );
}
