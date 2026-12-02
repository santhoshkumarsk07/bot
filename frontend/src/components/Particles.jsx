import { useEffect, useState } from "react";

// Ambient floating dust + a one-shot celebration (profit = rising sparkles + a
// growing plant; loss = a drifting falling leaf). Original artwork.
export default function Particles({ enabled = true, burst }) {
  const [sparks, setSparks] = useState([]);
  const reduce = typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  useEffect(() => {
    if (!burst || reduce) return;
    const n = 14;
    const items = Array.from({ length: n }, (_, i) => ({
      id: `${burst.id}-${i}`,
      type: burst.type,
      left: 30 + Math.random() * 40,
      delay: Math.random() * 0.8,
    }));
    setSparks(items);
    const t = setTimeout(() => setSparks([]), 3600);
    return () => clearTimeout(t);
  }, [burst, reduce]);

  if (reduce || !enabled) return null;

  const dots = Array.from({ length: 10 }, (_, i) => ({
    id: i,
    left: Math.random() * 100,
    size: 2 + Math.random() * 4,
    dur: 16 + Math.random() * 18,
    delay: Math.random() * 10,
  }));

  return (
    <>
      <div className="fx-layer" aria-hidden>
        {dots.map((d) => (
          <span key={d.id} className="fx-dot" style={{
            left: `${d.left}%`, bottom: "-10px", width: d.size, height: d.size,
            animationDuration: `${d.dur}s`, animationDelay: `${d.delay}s`,
          }} />
        ))}
        {sparks.map((s) =>
          s.type === "profit" ? (
            <span key={s.id} className="fx-spark" style={{ left: `${s.left}%`, bottom: "8vh", animationDelay: `${s.delay}s` }} />
          ) : (
            <span key={s.id} className="fx-leaf" style={{ left: `${s.left}%`, animationDelay: `${s.delay}s` }} />
          )
        )}
      </div>
      {burst && burst.type === "profit" && !reduce && (
        <svg className="fx-plant" width="120" height="90" viewBox="0 0 120 90" key={burst.id} aria-hidden>
          <path d="M60 90 L60 40" stroke="var(--profit)" strokeWidth="3" fill="none" />
          <path d="M60 60 q-22 -6 -30 -24 q24 -2 30 20 Z" fill="var(--mint)" />
          <path d="M60 50 q22 -6 30 -24 q-24 -2 -30 20 Z" fill="var(--profit)" />
          <circle cx="60" cy="38" r="5" fill="var(--mint)" />
        </svg>
      )}
    </>
  );
}
