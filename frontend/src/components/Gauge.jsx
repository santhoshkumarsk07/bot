/** Semicircle arc gauge (e.g. win rate). value 0–100. */
export default function Gauge({ value, label, max = 100, color }) {
  const v = Math.max(0, Math.min(max, value));
  const pct = v / max;
  const r = 52;
  const cx = 70, cy = 66;
  const start = Math.PI, end = 0; // left to right semicircle
  const ang = start + (end - start) * pct;
  const x = cx + r * Math.cos(ang);
  const y = cy + r * Math.sin(ang);
  const arc = (a) => {
    const large = 0; // <=180°
    const sx = cx + r * Math.cos(start), sy = cy + r * Math.sin(start);
    return `M ${sx} ${sy} A ${r} ${r} 0 ${large} 1 ${cx + r * Math.cos(a)} ${cy + r * Math.sin(a)}`;
  };
  const stroke = color || "var(--brand)";
  return (
    <svg viewBox="0 0 140 86" style={{ width: "100%", maxWidth: 160, display: "block", margin: "0 auto" }}>
      <path d={arc(end)} fill="none" stroke="var(--border)" strokeWidth="9" strokeLinecap="round" />
      <path d={arc(ang)} fill="none" stroke={stroke} strokeWidth="9" strokeLinecap="round"
            style={{ filter: `drop-shadow(0 0 6px ${stroke})` }} />
      <circle cx={x} cy={y} r="5" fill={stroke} />
      <text x={cx} y={cy - 6} textAnchor="middle" className="num"
            style={{ fontSize: 22, fontWeight: 700, fill: "var(--text-hi)" }}>
        {Math.round(v)}%
      </text>
      <text x={cx} y={cy + 12} textAnchor="middle" style={{ fontSize: 10, fill: "var(--text-lo)" }}>
        {label}
      </text>
    </svg>
  );
}
