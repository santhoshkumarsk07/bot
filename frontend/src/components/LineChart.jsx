/**
 * Minimal dependency-free line chart rendered as inline SVG.
 * props.data: [{ x: number, y: number }]
 */
export default function LineChart({ data, height = 240, color = "#3b82f6" }) {
  const width = 720;
  const padding = { top: 16, right: 16, bottom: 24, left: 56 };
  const innerW = width - padding.left - padding.right;
  const innerH = height - padding.top - padding.bottom;

  if (!data || data.length < 2) return null;

  const xs = data.map((d) => d.x);
  const ys = data.map((d) => d.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  let minY = Math.min(...ys);
  let maxY = Math.max(...ys);
  if (minY === maxY) {
    minY -= 1;
    maxY += 1;
  }

  const sx = (x) =>
    padding.left + ((x - minX) / (maxX - minX || 1)) * innerW;
  const sy = (y) =>
    padding.top + innerH - ((y - minY) / (maxY - minY || 1)) * innerH;

  const path = data
    .map((d, i) => `${i === 0 ? "M" : "L"} ${sx(d.x).toFixed(1)} ${sy(d.y).toFixed(1)}`)
    .join(" ");

  const areaPath =
    `${path} L ${sx(maxX).toFixed(1)} ${sy(minY).toFixed(1)}` +
    ` L ${sx(minX).toFixed(1)} ${sy(minY).toFixed(1)} Z`;

  const ticks = 4;
  const yTicks = Array.from({ length: ticks + 1 }, (_, i) => {
    const v = minY + ((maxY - minY) / ticks) * i;
    return { v, y: sy(v) };
  });

  const zeroLine = minY < 0 && maxY > 0 ? sy(0) : null;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="chart"
      preserveAspectRatio="xMidYMid meet"
      role="img"
      aria-label="line chart"
    >
      <defs>
        <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.28" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>

      {yTicks.map((t, i) => (
        <g key={i}>
          <line
            x1={padding.left}
            x2={width - padding.right}
            y1={t.y}
            y2={t.y}
            className="grid-line"
          />
          <text x={padding.left - 8} y={t.y + 4} className="axis-label" textAnchor="end">
            {Math.round(t.v).toLocaleString("en-IN")}
          </text>
        </g>
      ))}

      {zeroLine !== null && (
        <line
          x1={padding.left}
          x2={width - padding.right}
          y1={zeroLine}
          y2={zeroLine}
          className="zero-line"
        />
      )}

      <path d={areaPath} fill="url(#areaGrad)" />
      <path d={path} fill="none" stroke={color} strokeWidth="2" />
    </svg>
  );
}
