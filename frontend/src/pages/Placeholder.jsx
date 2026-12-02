import { useLocation } from "react-router-dom";
import { PAGES } from "../nav.js";

const BLURB = {
  "/": "Your cockpit: ambient wallpaper, total P&L pill, live clock, stat tiles, open positions, and the profit/loss particle animations.",
  "/nifty": "Nifty options strategy family — grid of running variants with live P&L, parameters and sparklines.",
  "/sensex": "Sensex options strategy family — grid of running variants with live P&L.",
  "/scheduler": "Weekday × strategy schedule, auto-login status, and start/stop controls.",
  "/analytics": "Deep options analytics: heatmaps, equity + drawdown, diverging bars, premium buckets.",
  "/edge": "Which strategies to keep, watch or drop — classification, scatter plot and rules.",
  "/chronicle": "The full journal: daily and monthly bars, records and streaks.",
  "/time-machine": "Replay any trading day tick-by-tick with a scrubber and event explanations.",
  "/clock": "Radial clock of P&L by time bucket, plus weekday × half-hour heatmaps.",
  "/what-if": "Toggle filters (entry windows, skip days, gaps) and see the counterfactual equity curve.",
  "/regime": "Performance by market regime, with regime-shaded index charts.",
  "/funnel": "Signal funnel: rules fired → sent → accepted → filled, with missed-signal reasons.",
  "/combos": "Combine strategies and see joint P&L, drawdown and correlation.",
  "/chart-desk": "Semi-algo manual trading: live premium chart with a drag position tool.",
  "/settings": "Dhan connection, Telegram, charges, holidays, capital, kill switch, wallpapers, themes, users.",
};

export default function Placeholder() {
  const { pathname } = useLocation();
  const page = PAGES.find((p) => p.to === pathname);
  return (
    <div className="phase-card rise">
      <div className="phase-inner">
        <div
          className="brand-mark"
          style={{ margin: "0 auto 18px", width: 48, height: 48, fontSize: 22, background: page?.color }}
        >
          {page?.ico}
        </div>
        {page?.phase && <div className="phase-badge">PHASE {page.phase}</div>}
        <h1>{page?.label || "Coming soon"}</h1>
        <p>{BLURB[pathname] || "This page is part of a later build phase."}</p>
        <p className="muted" style={{ marginTop: 14, fontSize: 12 }}>
          The design system, shell and navigation (Phase 2) are live — this page's content lands in its phase.
        </p>
      </div>
    </div>
  );
}
