import { useEffect, useRef, useState } from "react";

// Indian number formatting: ₹3,87,245 ; compact lakhs/crores as L / Cr.
export function inr(n, { sign = false } = {}) {
  const v = Math.round(n);
  const s = v < 0 ? "-" : sign ? "+" : "";
  return `${s}₹${Math.abs(v).toLocaleString("en-IN")}`;
}

export function inrCompact(n) {
  const abs = Math.abs(n);
  const s = n < 0 ? "-" : "";
  if (abs >= 1e7) return `${s}₹${(abs / 1e7).toFixed(2)} Cr`;
  if (abs >= 1e5) return `${s}₹${(abs / 1e5).toFixed(2)} L`;
  return inr(n);
}

export function num(n, d = 2) {
  return Number(n).toLocaleString("en-IN", { maximumFractionDigits: d });
}

// Smoothly animate a number toward `target` (respects reduced motion).
export function useCountUp(target, duration = 600) {
  const [val, setVal] = useState(target);
  const fromRef = useRef(target);
  const rafRef = useRef(null);

  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      setVal(target);
      return;
    }
    const from = fromRef.current;
    const start = performance.now();
    cancelAnimationFrame(rafRef.current);
    function tick(now) {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setVal(from + (target - from) * eased);
      if (t < 1) rafRef.current = requestAnimationFrame(tick);
      else fromRef.current = target;
    }
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [target, duration]);

  return val;
}
