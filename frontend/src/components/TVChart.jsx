import { useEffect, useRef, useState } from "react";
import { createChart, CandlestickSeries, HistogramSeries } from "lightweight-charts";
import { api } from "../api.js";

const cssVar = (n, f) => (getComputedStyle(document.documentElement).getPropertyValue(n).trim() || f);

/** Reusable TradingView (Lightweight Charts) candlestick + volume chart on real
 *  data from /api/market/candles. Responsive via autoSize. */
export default function TVChart({ symbol, interval = "1d", height = 360, showVolume = true, onMeta }) {
  const elRef = useRef(null);
  const chartRef = useRef(null);
  const candleRef = useRef(null);
  const volRef = useRef(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!elRef.current) return;
    const border = cssVar("--border", "#22232a");
    const chart = createChart(elRef.current, {
      autoSize: true,
      layout: { background: { color: "transparent" }, textColor: cssVar("--text-mid", "#94a3b8"),
                fontFamily: cssVar("--font-mono", "monospace") },
      grid: { vertLines: { color: border }, horzLines: { color: border } },
      rightPriceScale: { borderColor: border },
      timeScale: { borderColor: border, rightOffset: 3 },
      crosshair: { mode: 0 },
    });
    const candle = chart.addSeries(CandlestickSeries, {
      upColor: cssVar("--profit", "#22c55e"), downColor: cssVar("--loss", "#f43f5e"),
      wickUpColor: cssVar("--profit", "#22c55e"), wickDownColor: cssVar("--loss", "#f43f5e"),
      borderVisible: false,
    });
    chartRef.current = chart; candleRef.current = candle;
    if (showVolume) {
      const vol = chart.addSeries(HistogramSeries, { priceFormat: { type: "volume" }, priceScaleId: "" });
      vol.priceScale().applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } });
      volRef.current = vol;
    }
    return () => { chart.remove(); chartRef.current = null; };
  }, [showVolume]);

  useEffect(() => {
    let alive = true;
    setLoading(true); setError("");
    api(`/api/market/candles?symbol=${encodeURIComponent(symbol)}&interval=${interval}`)
      .then((r) => {
        if (!alive || !candleRef.current) return;
        const up = cssVar("--profit", "#22c55e"), dn = cssVar("--loss", "#f43f5e");
        candleRef.current.setData(r.candles.map((c) => ({ time: c.time, open: c.open, high: c.high, low: c.low, close: c.close })));
        if (volRef.current) volRef.current.setData(r.candles.map((c) => ({ time: c.time, value: c.volume, color: (c.close >= c.open ? up : dn) + "44" })));
        chartRef.current.timeScale().applyOptions({ timeVisible: !["1d", "1wk", "1mo"].includes(interval) });
        chartRef.current.timeScale().fitContent();
        setLoading(false);
        if (onMeta) {
          const last = r.candles.at(-1), prev = r.candles.at(-2) || last;
          onMeta(last ? { source: r.source, price: last.close, chg: last.close - prev.close,
                          chgPct: prev.close ? ((last.close - prev.close) / prev.close) * 100 : 0 } : null);
        }
      })
      .catch((e) => { if (alive) { setError(e.message); setLoading(false); } });
    return () => { alive = false; };
  }, [symbol, interval]);  // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div style={{ position: "relative" }}>
      <div ref={elRef} style={{ width: "100%", height }} />
      {loading && <div className="muted" style={{ position: "absolute", top: 10, left: 12, fontSize: 12 }}>loading…</div>}
      {error && <div className="alert alert-error" style={{ margin: 8 }}>{error}</div>}
    </div>
  );
}
