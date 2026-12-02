import { useEffect, useState } from "react";

function istNow() {
  const now = new Date();
  const utc = now.getTime() + now.getTimezoneOffset() * 60000;
  return new Date(utc + 5.5 * 3600000);
}
function isOpen(d) {
  const day = d.getDay();
  if (day === 0 || day === 6) return false;
  const mins = d.getHours() * 60 + d.getMinutes();
  return mins >= 555 && mins <= 930; // 09:15–15:30 IST
}

export default function MarketClock() {
  const [now, setNow] = useState(istNow());
  useEffect(() => {
    const t = setInterval(() => setNow(istNow()), 1000);
    return () => clearInterval(t);
  }, []);
  const hh = String(now.getHours()).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");
  const ss = String(now.getSeconds()).padStart(2, "0");
  return (
    <div className="market-clock" title="Indian market hours 09:15–15:30 IST">
      {hh}:{mm}:<span className="dim">{ss}</span> IST
    </div>
  );
}

export function marketOpen() {
  return isOpen(istNow());
}
