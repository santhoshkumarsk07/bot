// Cockpit navigation structure — shared by the icon rail and command palette.
// Every page is built; `phase` is kept only as a build-history tag (unused by UI).

export const NAV = [
  { section: "Floor" },
  { to: "/", label: "Dashboard", ico: "◈", color: "#8b5cf6", phase: 3 },
  { to: "/nifty", label: "Nifty", ico: "N", color: "#22c55e", phase: 5 },
  { to: "/sensex", label: "Sensex", ico: "S", color: "#3b82f6", phase: 5 },
  { to: "/scheduler", label: "Scheduler", ico: "◷", color: "#f59e0b", phase: 4 },

  { section: "Analytics" },
  { to: "/analytics", label: "Options Analytics", ico: "▤", color: "#06b6d4", phase: 6 },
  { to: "/edge", label: "Edge", ico: "✦", color: "#34d399", phase: 6 },
  { to: "/chronicle", label: "Chronicle", ico: "❏", color: "#a78bfa", phase: 6 },
  { to: "/time-machine", label: "Time Machine", ico: "⏮", color: "#f97316", phase: 8 },
  { to: "/clock", label: "Clock", ico: "◴", color: "#f43f5e", phase: 7 },
  { to: "/what-if", label: "What-If Lab", ico: "⚗", color: "#14b8a6", phase: 7 },
  { to: "/regime", label: "Market Regime", ico: "◧", color: "#3b82f6", phase: 7 },
  { to: "/funnel", label: "Signal Funnel", ico: "⧗", color: "#8b5cf6", phase: 7 },
  { to: "/combos", label: "Combos", ico: "⧉", color: "#06b6d4", phase: 7 },

  { section: "Desk" },
  { to: "/charts", label: "Charts", ico: "▦", color: "#38bdf8", phase: 13 },
  { to: "/chart-desk", label: "Chart Desk", ico: "◪", color: "#22c55e", phase: 9 },
  { to: "/backtest", label: "Backtest", ico: "◫", color: "#a78bfa" },
  { to: "/ai", label: "AI Analyst", ico: "✦", color: "#d946ef", phase: 10 },

  { section: "System" },
  { to: "/live", label: "Live Control", ico: "⏻", color: "#f43f5e", phase: 11 },
  { to: "/brokers", label: "Brokers", ico: "⌁", color: "#f59e0b" },
  { to: "/risk", label: "Risk & Audit", ico: "⛉", color: "#f43f5e" },
  { to: "/org", label: "Organization", ico: "⚑", color: "#8b5cf6" },
  { to: "/settings", label: "Settings", ico: "⚙", color: "#64748b", phase: 10 },
];

export const PAGES = NAV.filter((n) => n.to);
