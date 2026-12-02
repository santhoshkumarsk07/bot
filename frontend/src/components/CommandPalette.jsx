import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PAGES } from "../nav.js";

const CATEGORIES = ["All", "Floor", "Analytics", "Desk", "System"];

// Map a page to its section for category filtering.
function sectionOf(page, nav) {
  let current = "";
  for (const n of nav) {
    if (n.section) current = n.section;
    if (n === page) return current;
  }
  return "";
}

export default function CommandPalette({ open, onClose, nav }) {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("All");

  useEffect(() => {
    if (open) {
      setQ("");
      setCat("All");
    }
  }, [open]);

  useEffect(() => {
    function onKey(e) {
      if (e.key === "Escape") onClose();
    }
    if (open) {
      window.addEventListener("keydown", onKey);
      return () => window.removeEventListener("keydown", onKey);
    }
  }, [open, onClose]);

  const withSection = useMemo(
    () => PAGES.map((p) => ({ ...p, _section: sectionOf(p, nav) })),
    [nav]
  );

  const filtered = withSection.filter((p) => {
    const matchCat = cat === "All" || p._section === cat;
    const matchQ = !q || p.label.toLowerCase().includes(q.toLowerCase());
    return matchCat && matchQ;
  });

  if (!open) return null;

  function go(to) {
    onClose();
    navigate(to);
  }

  const tiles = withSection.filter((p) => !p._section || p._section !== "System").slice(0, 10);

  return (
    <div className="cmdk-overlay" onClick={onClose}>
      <div className="cmdk-box" onClick={(e) => e.stopPropagation()}>
        <input
          autoFocus
          className="cmdk-search"
          placeholder="Search pages, strategies, actions…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && filtered[0]) go(filtered[0].to);
          }}
        />
        <div className="cmdk-chips">
          {CATEGORIES.map((c) => (
            <button
              key={c}
              className={`cmdk-chip ${cat === c ? "active" : ""}`}
              onClick={() => setCat(c)}
            >
              {c}
            </button>
          ))}
        </div>

        {!q && (
          <div className="cmdk-grid">
            {tiles.map((p) => (
              <div key={p.to} className="cmdk-tile" onClick={() => go(p.to)}>
                <div className="cmdk-tile-ico" style={{ background: p.color }}>
                  {p.ico}
                </div>
                <div className="cmdk-tile-label">{p.label}</div>
              </div>
            ))}
          </div>
        )}

        <div className="cmdk-list">
          {filtered.map((p) => (
            <div key={p.to} className="cmdk-row" onClick={() => go(p.to)}>
              <span className="dotbadge" style={{ background: p.color }} />
              <span style={{ flex: 1 }}>{p.label}</span>
              {p.phase && <span className="badge badge-paper">Phase {p.phase}</span>}
            </div>
          ))}
          {filtered.length === 0 && <div className="muted" style={{ padding: 10 }}>No matches.</div>}
        </div>
      </div>
    </div>
  );
}
