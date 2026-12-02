import { useEffect, useRef } from "react";
import { useTheme, THEMES, ACCENTS } from "../theme.jsx";

const THEME_SWATCH = {
  ambient: "linear-gradient(135deg,#1a1430,#0b0b0f)",
  dark: "#08080b",
  light: "#eef1f6",
  glass: "linear-gradient(135deg,rgba(255,255,255,.3),rgba(255,255,255,.05))",
};
const ACCENT_DOT = { purple: "#8b5cf6", teal: "#14b8a6", amber: "#f59e0b", rose: "#f43f5e" };

export default function ThemePicker({ open, onClose }) {
  const { theme, setTheme, accent, setAccent } = useTheme();
  const ref = useRef(null);

  useEffect(() => {
    function onDoc(e) {
      if (open && ref.current && !ref.current.contains(e.target)) onClose();
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="theme-pop" ref={ref}>
      <h4>Theme</h4>
      <div className="swatches">
        {THEMES.map((t) => (
          <div
            key={t}
            className={`swatch ${theme === t ? "active" : ""}`}
            style={{ background: THEME_SWATCH[t] }}
            title={t}
            onClick={() => setTheme(t)}
          />
        ))}
      </div>
      <h4>Accent</h4>
      <div className="dot-row">
        {ACCENTS.map((a) => (
          <div
            key={a}
            className={`dot ${accent === a ? "active" : ""}`}
            style={{ background: ACCENT_DOT[a] }}
            title={a}
            onClick={() => setAccent(a)}
          />
        ))}
      </div>
    </div>
  );
}
