import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../auth.jsx";
import { NAV } from "../nav.js";
import MarketClock, { marketOpen } from "./MarketClock.jsx";
import CommandPalette from "./CommandPalette.jsx";
import ThemePicker from "./ThemePicker.jsx";

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [cmdOpen, setCmdOpen] = useState(false);
  const [themeOpen, setThemeOpen] = useState(false);
  const [open, setOpen] = useState(marketOpen());

  useEffect(() => {
    const t = setInterval(() => setOpen(marketOpen()), 15000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    function onKey(e) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function handleLogout() {
    logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="cockpit">
      <div className="ambient-bg" />

      <div className="brand-cell">
        <span className="brand-mark">A</span>
      </div>

      <header className="topbar">
        <strong style={{ fontSize: 14, letterSpacing: "-0.3px" }}>AlgoDesk</strong>
        <span className={`status-pill pill-market ${open ? "open" : ""}`}>
          <span className="pill-dot" />
          {open ? "MARKET OPEN" : "CLOSED"}
        </span>
        <span className="status-pill pill-mode">
          <span className="pill-dot" /> PAPER
        </span>

        <div className="page-tabs">
          <span className="page-tab active">Nifty <span className="tab-pnl pos">+0</span></span>
          <span className="page-tab">Sensex <span className="tab-pnl">+0</span></span>
        </div>

        <div className="topbar-right">
          <button className="cmdk-trigger" onClick={() => setCmdOpen(true)}>
            Search <kbd>⌘K</kbd>
          </button>
          <MarketClock />
          <button className="icon-btn" title="Theme" onClick={() => setThemeOpen((v) => !v)}>
            ◑
          </button>
          <button className="icon-btn" title="Notifications">◔</button>
          <button
            className="icon-btn"
            title={`${user?.name} · ${user?.role} — sign out`}
            onClick={handleLogout}
            style={{ fontWeight: 700 }}
          >
            {(user?.name || "?")[0].toUpperCase()}
          </button>
        </div>
      </header>

      <aside className="rail">
        {NAV.map((item, i) =>
          item.section ? (
            <div className="rail-section" key={`s${i}`}>{item.section}</div>
          ) : (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) => `rail-link ${isActive ? "active" : ""}`}
            >
              <span className="rail-ico" style={{ color: item.color }}>{item.ico}</span>
              <span className="rail-label">{item.label}</span>
            </NavLink>
          )
        )}
      </aside>

      <main className="main">{children}</main>

      <ThemePicker open={themeOpen} onClose={() => setThemeOpen(false)} />
      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} nav={NAV} />
    </div>
  );
}
