import { useEffect, useState } from "react";

/** Wraps a chart in an inline view with an expand button that opens a large
 *  modal. `render(height)` is called for both the inline and the big view, so it
 *  works for any chart that takes a height (TVChart, PremiumPathChart, …). */
export default function ExpandableChart({ render, inlineHeight = 300, label = "Chart" }) {
  const [big, setBig] = useState(false);

  useEffect(() => {
    if (!big) return;
    const onKey = (e) => e.key === "Escape" && setBig(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [big]);

  const bigH = typeof window !== "undefined" ? Math.round(window.innerHeight * 0.72) : 600;

  return (
    <div style={{ position: "relative" }}>
      <button className="chart-expand" title="Expand chart" onClick={() => setBig(true)}>⤢</button>
      {render(inlineHeight)}
      {big && (
        <div className="modal-scrim" onClick={() => setBig(false)}>
          <div className="modal-box" onClick={(e) => e.stopPropagation()}>
            <div className="panel-head" style={{ marginBottom: 10 }}>
              <h2 style={{ margin: 0 }}>{label}</h2>
              <button className="icon-btn" onClick={() => setBig(false)}>✕</button>
            </div>
            {render(bigH)}
          </div>
        </div>
      )}
    </div>
  );
}
