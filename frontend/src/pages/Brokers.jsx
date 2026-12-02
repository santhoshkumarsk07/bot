import { useEffect, useState } from "react";
import { api } from "../api.js";

export default function Brokers() {
  const [providers, setProviders] = useState({});
  const [accounts, setAccounts] = useState([]);
  const [provider, setProvider] = useState("paper");
  const [label, setLabel] = useState("");
  const [config, setConfig] = useState({});
  const [secrets, setSecrets] = useState({});
  const [liveEnabled, setLiveEnabled] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      const [p, a] = await Promise.all([
        api("/api/brokers/providers"),
        api("/api/brokers/accounts"),
      ]);
      setProviders(p);
      setAccounts(a);
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);

  const spec = providers[provider];

  function changeProvider(p) {
    setProvider(p);
    setConfig({});
    setSecrets({});
    setLiveEnabled(false);
  }

  async function connect(e) {
    e.preventDefault();
    setError("");
    setMsg("");
    setBusy(true);
    try {
      await api("/api/brokers/accounts", {
        method: "POST",
        body: { provider, label, config, secrets, live_enabled: liveEnabled },
      });
      setMsg("Broker account saved. Credentials are encrypted at rest.");
      setLabel("");
      setConfig({});
      setSecrets({});
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function test(id) {
    setError("");
    setMsg("");
    try {
      const r = await api(`/api/brokers/accounts/${id}/test`, { method: "POST" });
      setMsg(r.ok ? `Connection OK: ${JSON.stringify(r.info)}` : `Test failed: ${r.error}`);
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  async function toggleLive(id, enabled) {
    setError("");
    try {
      await api(`/api/brokers/accounts/${id}/live?enabled=${enabled}`, { method: "POST" });
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  async function remove(id) {
    if (!confirm("Disconnect and delete this broker account?")) return;
    try {
      await api(`/api/brokers/accounts/${id}`, { method: "DELETE" });
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div>
      <div className="page-head">
        <h1>Brokers</h1>
        <p>Credentials are encrypted at rest and never returned by the API. Live orders also require the server's global live switch.</p>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert alert-info">{msg}</div>}

      <section className="panel">
        <div className="panel-head"><h2>Connect an account</h2></div>
        <form onSubmit={connect}>
          <div className="form-grid">
            <label>Provider
              <select value={provider} onChange={(e) => changeProvider(e.target.value)}>
                {Object.entries(providers).map(([key, v]) => (
                  <option key={key} value={key}>{v.label}</option>
                ))}
              </select>
            </label>
            <label>Label
              <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. My Kotak account" />
            </label>
          </div>

          {spec && spec.config_fields.length > 0 && (
            <>
              <div className="panel-sub" style={{ marginTop: 4 }}>Connection details</div>
              <div className="form-grid">
                {spec.config_fields.map((f) => (
                  <label key={f}>{f}
                    <input value={config[f] || ""} onChange={(e) => setConfig((c) => ({ ...c, [f]: e.target.value }))} />
                  </label>
                ))}
              </div>
            </>
          )}

          {spec && spec.secret_fields.length > 0 && (
            <>
              <div className="panel-sub" style={{ marginTop: 4 }}>Secrets (encrypted)</div>
              <div className="form-grid">
                {spec.secret_fields.map((f) => (
                  <label key={f}>{f}
                    <input type="password" autoComplete="new-password" value={secrets[f] || ""}
                      onChange={(e) => setSecrets((s) => ({ ...s, [f]: e.target.value }))} />
                  </label>
                ))}
              </div>
            </>
          )}

          {spec && spec.supports_live && (
            <label style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
              <input type="checkbox" checked={liveEnabled} onChange={(e) => setLiveEnabled(e.target.checked)} style={{ width: "auto" }} />
              Enable live trading for this account (still gated by the server switch)
            </label>
          )}

          <div className="form-actions">
            <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save account"}</button>
          </div>
        </form>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Connected accounts</h2>
          <span className="muted" style={{ fontSize: 12 }}>{accounts.length} connected</span>
        </div>
        {accounts.length === 0 ? (
          <p className="muted">No broker accounts yet. Paper trading is used by default.</p>
        ) : (
          <table className="table">
            <thead>
              <tr><th>Label</th><th>Provider</th><th>Status</th><th>Mode</th><th></th></tr>
            </thead>
            <tbody>
              {accounts.map((a) => (
                <tr key={a.id}>
                  <td style={{ fontWeight: 600 }}>{a.label}</td>
                  <td>{a.provider}</td>
                  <td><span className={`badge badge-${a.status === "connected" ? "open" : "closed"}`}>{a.status}</span></td>
                  <td><span className={`badge badge-${a.live_enabled ? "live" : "paper"}`}>{a.live_enabled ? "LIVE" : "paper"}</span></td>
                  <td className="row-actions">
                    <button className="btn btn-small" onClick={() => test(a.id)}>Test</button>
                    <button className="btn btn-small" onClick={() => toggleLive(a.id, !a.live_enabled)}>
                      {a.live_enabled ? "Disable live" : "Enable live"}
                    </button>
                    <button className="btn btn-small btn-danger" onClick={() => remove(a.id)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
