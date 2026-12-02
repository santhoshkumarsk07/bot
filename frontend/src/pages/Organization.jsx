import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";

export default function Organization() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [form, setForm] = useState({ name: "", email: "", password: "", role: "trader" });
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const isAdmin = user?.role === "admin";

  async function load() {
    try {
      setData(await api("/api/org"));
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);

  async function addMember(e) {
    e.preventDefault();
    setError("");
    setMsg("");
    setBusy(true);
    try {
      await api("/api/org/members", { method: "POST", body: form });
      setMsg(`Added ${form.email} as ${form.role}.`);
      setForm({ name: "", email: "", password: "", role: "trader" });
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function changeRole(id, role) {
    setError("");
    try {
      await api(`/api/org/members/${id}/role`, { method: "PATCH", body: { role } });
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  async function removeMember(id) {
    if (!confirm("Remove this member?")) return;
    try {
      await api(`/api/org/members/${id}`, { method: "DELETE" });
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  if (!data) return <div className="muted">Loading…</div>;
  const roles = data.roles || ["admin", "trader", "viewer"];

  return (
    <div>
      <div className="page-head">
        <h1>Organization</h1>
        <p>{data.organization?.name} · roles control who can trade, configure, and administer.</p>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {msg && <div className="alert alert-info">{msg}</div>}

      {!isAdmin && (
        <div className="alert alert-info">
          You are a <strong>{user?.role}</strong>. Only admins can manage members and roles.
        </div>
      )}

      {isAdmin && (
        <section className="panel">
          <div className="panel-head"><h2>Add member</h2></div>
          <form onSubmit={addMember}>
            <div className="form-grid">
              <label>Name
                <input value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} required />
              </label>
              <label>Email
                <input type="email" value={form.email} onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))} required />
              </label>
              <label>Temp password
                <input type="password" value={form.password} onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
                  placeholder="8+ chars, a letter and a number" required />
              </label>
              <label>Role
                <select value={form.role} onChange={(e) => setForm((f) => ({ ...f, role: e.target.value }))}>
                  {roles.map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
              </label>
            </div>
            <div className="form-actions">
              <button className="btn btn-primary" disabled={busy}>{busy ? "Adding…" : "Add member"}</button>
            </div>
          </form>
        </section>
      )}

      <section className="panel">
        <div className="panel-head">
          <h2>Members</h2>
          <span className="muted" style={{ fontSize: 12 }}>{data.members.length} total</span>
        </div>
        <table className="table">
          <thead>
            <tr><th>Name</th><th>Email</th><th>Role</th>{isAdmin && <th></th>}</tr>
          </thead>
          <tbody>
            {data.members.map((m) => (
              <tr key={m.id}>
                <td style={{ fontWeight: 600 }}>
                  {m.name} {m.id === data.me.id && <span className="muted">(you)</span>}
                </td>
                <td>{m.email}</td>
                <td>
                  {isAdmin ? (
                    <select value={m.role} onChange={(e) => changeRole(m.id, e.target.value)} style={{ padding: "4px 8px" }}>
                      {roles.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                  ) : (
                    <span className="badge badge-paper">{m.role}</span>
                  )}
                </td>
                {isAdmin && (
                  <td>
                    {m.id !== data.me.id && (
                      <button className="btn btn-small btn-danger" onClick={() => removeMember(m.id)}>Remove</button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <div className="panel-head"><h2>What each role can do</h2></div>
        <table className="table">
          <thead><tr><th>Role</th><th>Permissions</th></tr></thead>
          <tbody>
            <tr><td><span className="badge badge-live">admin</span></td><td>Everything: manage members & roles, risk limits, broker accounts, trade.</td></tr>
            <tr><td><span className="badge badge-buy">trader</span></td><td>Place & cancel orders, run strategies, create/edit strategies, use the kill switch.</td></tr>
            <tr><td><span className="badge badge-closed">viewer</span></td><td>Read-only: dashboards, backtests, reports. Cannot trade or change settings.</td></tr>
          </tbody>
        </table>
      </section>
    </div>
  );
}
