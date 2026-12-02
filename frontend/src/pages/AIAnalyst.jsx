import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";

const SEV = {
  good: { c: "var(--profit)", icon: "✓" },
  warn: { c: "var(--warn)", icon: "!" },
  bad: { c: "var(--loss)", icon: "✕" },
  info: { c: "var(--brand)", icon: "i" },
};

export default function AIAnalyst() {
  const [status, setStatus] = useState(null);
  const [review, setReview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showSent, setShowSent] = useState(false);

  const [msgs, setMsgs] = useState([
    { who: "ai", text: "Ask me about your book — overall P&L, your best or worst strategy, weekday, market regime, time of day, or CE vs PE." },
  ]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const feedRef = useRef(null);

  useEffect(() => {
    api("/api/options/ai/status").then(setStatus).catch(() => {});
    runReview();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { if (feedRef.current) feedRef.current.scrollTop = feedRef.current.scrollHeight; }, [msgs]);

  async function runReview() {
    setLoading(true); setError("");
    try { setReview(await api("/api/options/ai/review")); }
    catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }

  async function send() {
    const q = input.trim();
    if (!q || sending) return;
    setInput(""); setMsgs((m) => [...m, { who: "me", text: q }]);
    setSending(true);
    try {
      const r = await api("/api/options/ai/chat", { method: "POST", body: { message: q } });
      setMsgs((m) => [...m, { who: "ai", text: r.reply, by: r.generated_by }]);
    } catch (e) {
      setMsgs((m) => [...m, { who: "ai", text: `Couldn't answer: ${e.message}` }]);
    } finally { setSending(false); }
  }

  return (
    <div className="rise">
      <div className="page-head" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div><h1>AI Analyst</h1><p>A review of your book and a chat to interrogate it. Works offline with a local analyst; connect Claude for richer prose.</p></div>
        {status && (
          <span className={`badge ${status.enabled ? "badge-live" : "badge-closed"}`} title={status.note}>
            {status.enabled ? `CLAUDE · ${status.model}` : "LOCAL ANALYST"}
          </span>
        )}
      </div>

      {status && !status.enabled && (
        <div className="alert" style={{ borderColor: "var(--border-hi)" }}>{status.note}</div>
      )}
      {error && <div className="alert alert-error">{error}</div>}

      <div className="dash-grid" style={{ gridTemplateColumns: "1fr 380px" }}>
        {/* review */}
        <section className="panel">
          <div className="panel-head">
            <h2>Strategy review</h2>
            <button className="btn btn-small" onClick={runReview} disabled={loading}>{loading ? "Reviewing…" : "Re-run"}</button>
          </div>
          {loading && !review ? <p className="muted">Analyzing your book…</p> : review && (
            <>
              <p style={{ fontSize: 14.5, lineHeight: 1.55, color: "var(--text-hi)" }}>{review.narrative}</p>
              {review.note && <p className="hint">{review.note}</p>}
              <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 14 }}>
                {review.findings.map((f, i) => {
                  const sv = SEV[f.severity] || SEV.info;
                  return (
                    <div key={i} style={{ display: "flex", gap: 12, padding: "11px 13px", borderRadius: 10,
                      border: "1px solid var(--border)", borderLeft: `3px solid ${sv.c}`, background: "var(--panel-2)" }}>
                      <span style={{ width: 20, height: 20, flexShrink: 0, borderRadius: "50%", background: sv.c, color: "#fff",
                        display: "grid", placeItems: "center", fontSize: 12, fontWeight: 800 }}>{sv.icon}</span>
                      <div>
                        <div style={{ fontWeight: 700, fontSize: 13.5 }}>{f.title}</div>
                        <div style={{ fontSize: 12.5, color: "var(--text-mid)", marginTop: 2 }}>{f.detail}</div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {review.summary_sent && (
                <div style={{ marginTop: 16 }}>
                  <button className="btn btn-small" onClick={() => setShowSent((v) => !v)}>
                    {showSent ? "Hide" : "Show"} exactly what {status?.enabled ? "is" : "would be"} sent
                  </button>
                  {showSent && (
                    <>
                      <p className="hint" style={{ marginTop: 10 }}>Aggregates only — no individual trades, no account details. This is the complete payload.</p>
                      <pre style={{ maxHeight: 280, overflow: "auto", fontSize: 11, background: "var(--panel-2)",
                        border: "1px solid var(--border)", borderRadius: 10, padding: 12 }}>
                        {JSON.stringify(review.summary_sent, null, 2)}
                      </pre>
                    </>
                  )}
                </div>
              )}
            </>
          )}
        </section>

        {/* chat */}
        <section className="panel" style={{ display: "flex", flexDirection: "column", maxHeight: 620 }}>
          <div className="panel-head"><h2>Ask the analyst</h2></div>
          <div ref={feedRef} style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10, padding: "4px 2px" }}>
            {msgs.map((m, i) => (
              <div key={i} style={{ alignSelf: m.who === "me" ? "flex-end" : "flex-start", maxWidth: "85%" }}>
                <div style={{ padding: "9px 12px", borderRadius: 12, fontSize: 13, lineHeight: 1.5,
                  background: m.who === "me" ? "var(--brand)" : "var(--panel-2)",
                  color: m.who === "me" ? "#fff" : "var(--text-hi)",
                  border: m.who === "me" ? "none" : "1px solid var(--border)" }}>{m.text}</div>
                {m.who === "ai" && m.by && <div style={{ fontSize: 10, color: "var(--text-lo)", marginTop: 3 }}>{m.by === "claude" ? "Claude" : "local analyst"}</div>}
              </div>
            ))}
            {sending && <div className="muted" style={{ fontSize: 12 }}>thinking…</div>}
          </div>
          <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
            <input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()}
                   placeholder="e.g. which strategy should I keep?" style={{ flex: 1 }} />
            <button className="btn btn-primary" onClick={send} disabled={sending}>Send</button>
          </div>
        </section>
      </div>
    </div>
  );
}
