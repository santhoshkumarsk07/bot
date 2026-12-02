import { useEffect, useState } from "react";
import { api } from "./api.js";

/** Fetches the strategy catalog once and exposes a lookup by key. */
export function useCatalog() {
  const [catalog, setCatalog] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/strategies/catalog")
      .then(setCatalog)
      .catch((e) => setError(e.message));
  }, []);

  const byKey = Object.fromEntries(catalog.map((s) => [s.key, s]));
  return { catalog, byKey, error };
}

export function money(n) {
  const sign = n < 0 ? "-" : "";
  return `${sign}₹${Math.abs(n).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
  })}`;
}
