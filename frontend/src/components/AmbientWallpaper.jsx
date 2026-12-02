import { useEffect, useRef, useState } from "react";

// Original procedural "scenes" (no photos). Each is a layered CSS gradient and a
// dominant HSL tint that colours the whole-page ambient background. Users can
// upload real wallpapers later (Settings, Phase 10).
const SCENES = [
  { name: "Aurora", tint: "265 55% 14%",
    bg: "radial-gradient(120% 90% at 20% 10%, #1b2a4a 0%, transparent 55%), radial-gradient(120% 90% at 90% 80%, #3a1d63 0%, transparent 55%), linear-gradient(160deg, #0a1020, #130b24)" },
  { name: "Sunset", tint: "22 60% 14%",
    bg: "radial-gradient(130% 90% at 10% 100%, #7c2d12 0%, transparent 55%), radial-gradient(120% 90% at 90% 0%, #4c1d4a 0%, transparent 55%), linear-gradient(160deg, #1a0f14, #241018)" },
  { name: "Ocean", tint: "195 55% 12%",
    bg: "radial-gradient(120% 90% at 85% 15%, #0e3a54 0%, transparent 55%), radial-gradient(120% 90% at 15% 90%, #0b3b47 0%, transparent 55%), linear-gradient(160deg, #06131c, #081f28)" },
  { name: "Forest", tint: "150 45% 12%",
    bg: "radial-gradient(120% 90% at 20% 15%, #14432e 0%, transparent 55%), radial-gradient(120% 90% at 90% 90%, #1c3a22 0%, transparent 55%), linear-gradient(160deg, #081510, #0c1a14)" },
  { name: "Nebula", tint: "300 45% 14%",
    bg: "radial-gradient(130% 90% at 80% 20%, #4a1d5e 0%, transparent 55%), radial-gradient(120% 90% at 10% 80%, #1d2b63 0%, transparent 55%), linear-gradient(160deg, #0c0a1c, #160b22)" },
];

export default function AmbientWallpaper({ interval = 45000 }) {
  const [idx, setIdx] = useState(0);
  const [prev, setPrev] = useState(null);
  const timer = useRef(null);

  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.documentElement.style.setProperty("--bg-tint", SCENES[0].tint);
    if (reduce) return;
    timer.current = setInterval(() => {
      setIdx((i) => {
        setPrev(i);
        const next = (i + 1) % SCENES.length;
        document.documentElement.style.setProperty("--bg-tint", SCENES[next].tint);
        return next;
      });
    }, interval);
    return () => clearInterval(timer.current);
  }, [interval]);

  const scene = SCENES[idx];
  return (
    <div className="wall-hero">
      {prev !== null && <div key={`p${prev}`} className="wall-layer" style={{ background: SCENES[prev].bg }} />}
      <div key={idx} className="wall-layer wall-in kenburns" style={{ background: scene.bg }} />
      <div className="wall-name">{scene.name}</div>
    </div>
  );
}
