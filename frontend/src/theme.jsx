import { createContext, useContext, useEffect, useState } from "react";

const ThemeContext = createContext(null);
const T_KEY = "algodesk_theme";
const A_KEY = "algodesk_accent";

export const THEMES = ["ambient", "dark", "light", "glass"];
export const ACCENTS = ["purple", "teal", "amber", "rose"];

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(() => localStorage.getItem(T_KEY) || "ambient");
  const [accent, setAccent] = useState(() => localStorage.getItem(A_KEY) || "purple");

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(T_KEY, theme);
  }, [theme]);
  useEffect(() => {
    document.documentElement.setAttribute("data-accent", accent);
    localStorage.setItem(A_KEY, accent);
  }, [accent]);

  return (
    <ThemeContext.Provider value={{ theme, setTheme, accent, setAccent }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}
