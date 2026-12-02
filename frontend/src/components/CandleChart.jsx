/**
 * Candlestick + volume chart with optional overlay lines and trade markers.
 * Original inline-SVG implementation; theme-aware via CSS variables.
 *
 * props:
 *   ohlc:   [{date, o, h, l, c, v}]
 *   overlays: [{ values:[number|null], color, label }]   (e.g. moving averages)
 *   markers:  [{ index, side: "BUY"|"SELL" }]
 *   height
 */
export default function CandleChart({ ohlc, overlays = [], markers = [], height = 320 }) {
  if (!ohlc || ohlc.length < 2) return null;

  const width = 980;
  const pad = { top: 12, right: 58, bottom: 22, left: 8 };
  const volH = Math.round(height * 0.18);
  const priceH = height - pad.top - pad.bottom - volH - 8;
  const innerW = width - pad.left - pad.right;

  const n = ohlc.length;
  const highs = ohlc.map((d) => d.h);
  const lows = ohlc.map((d) => d.l);
  let maxP = Math.max(...highs);
  let minP = Math.min(...lows);
  const padP = (maxP - minP) * 0.06 || 1;
  maxP += padP;
  minP -= padP;

  const maxV = Math.max(...ohlc.map((d) => d.v || 0)) || 1;

  const slot = innerW / n;
  const bw = Math.max(1, Math.min(slot * 0.62, 11));

  const x = (i) => pad.left + slot * i + slot / 2;
  const yP = (p) => pad.top + priceH - ((p - minP) / (maxP - minP || 1)) * priceH;
  const volTop = pad.top + priceH + 8;
  const yV = (v) => volTop + volH - (v / maxV) * volH;

  const ticks = 5;
  const priceTicks = Array.from({ length: ticks + 1 }, (_, i) => {
    const p = minP + ((maxP - minP) / ticks) * i;
    return { p, y: yP(p) };
  });

  // X date labels (about 6).
  const labelEvery = Math.max(1, Math.floor(n / 6));

  function linePath(values) {
    let d = "";
    let started = false;
    values.forEach((v, i) => {
      if (v == null || Number.isNaN(v)) {
        started = false;
        return;
      }
      d += `${started ? "L" : "M"} ${x(i).toFixed(1)} ${yP(v).toFixed(1)} `;
      started = true;
    });
    return d;
  }

  return (
    <div>
      {overlays.length > 0 && (
        <div className="chart-legend">
          {overlays.map((o) => (
            <span key={o.label}>
              <span className="legend-dot" style={{ background: o.color }} />
              {o.label}
            </span>
          ))}
          <span>
            <span className="legend-dot marker-buy" style={{ borderRadius: "50%" }} /> Buy
          </span>
          <span>
            <span className="legend-dot marker-sell" style={{ borderRadius: "50%" }} /> Sell
          </span>
        </div>
      )}
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="chart"
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label="candlestick chart"
      >
        {priceTicks.map((t, i) => (
          <g key={i}>
            <line x1={pad.left} x2={width - pad.right} y1={t.y} y2={t.y} className="grid-line" />
            <text x={width - pad.right + 5} y={t.y + 3} className="axis-label">
              {Math.round(t.p).toLocaleString("en-IN")}
            </text>
          </g>
        ))}

        {/* Volume */}
        {ohlc.map((d, i) => {
          const up = d.c >= d.o;
          const h = volTop + volH - yV(d.v || 0);
          return (
            <rect
              key={`v${i}`}
              x={x(i) - bw / 2}
              y={yV(d.v || 0)}
              width={bw}
              height={Math.max(0.5, h)}
              className={up ? "vol-up" : "vol-down"}
            />
          );
        })}

        {/* Candles */}
        {ohlc.map((d, i) => {
          const up = d.c >= d.o;
          const cls = up ? "candle-up" : "candle-down";
          const yO = yP(d.o);
          const yC = yP(d.c);
          const top = Math.min(yO, yC);
          const bodyH = Math.max(1, Math.abs(yC - yO));
          return (
            <g key={`c${i}`} className={cls}>
              <line x1={x(i)} x2={x(i)} y1={yP(d.h)} y2={yP(d.l)} strokeWidth="1" />
              <rect x={x(i) - bw / 2} y={top} width={bw} height={bodyH} />
            </g>
          );
        })}

        {/* Overlay lines */}
        {overlays.map((o) => (
          <path key={o.label} d={linePath(o.values)} fill="none" stroke={o.color} strokeWidth="1.5" opacity="0.9" />
        ))}

        {/* Trade markers */}
        {markers.map((m, i) => {
          const d = ohlc[m.index];
          if (!d) return null;
          const up = m.side === "BUY";
          const yy = up ? yP(d.l) + 12 : yP(d.h) - 12;
          const cls = up ? "marker-buy" : "marker-sell";
          const tri = up
            ? `${x(m.index)},${yy - 6} ${x(m.index) - 5},${yy + 4} ${x(m.index) + 5},${yy + 4}`
            : `${x(m.index)},${yy + 6} ${x(m.index) - 5},${yy - 4} ${x(m.index) + 5},${yy - 4}`;
          return <polygon key={`m${i}`} points={tri} className={cls} />;
        })}

        {/* X axis dates */}
        {ohlc.map((d, i) =>
          i % labelEvery === 0 ? (
            <text key={`x${i}`} x={x(i)} y={height - 6} className="axis-label" textAnchor="middle">
              {d.date.slice(5)}
            </text>
          ) : null
        )}
      </svg>
    </div>
  );
}
