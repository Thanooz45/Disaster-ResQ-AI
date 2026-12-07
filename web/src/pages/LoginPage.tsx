import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../components/AuthContext";

const DEMO_ROLES = [
  { role: "analyst", label: "Analyst", hint: "Events, uploads, review" },
  { role: "coordinator", label: "Coordinator", hint: "Priorities, plans, teams" },
  { role: "approver", label: "Approver", hint: "Approve assignments & alerts" },
  { role: "viewer", label: "Viewer", hint: "Read-only" },
  { role: "admin", label: "Admin", hint: "Full access" },
];

export function LoginPage() {
  const { loginWithDemoRole, loginWithPassword } = useAuth();
  const navigate = useNavigate();
  const [showPasswordLogin, setShowPasswordLogin] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleDemo = async (role: string) => {
    setBusy(true);
    setError(null);
    try {
      await loginWithDemoRole(role);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  const handlePassword = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await loginWithPassword(email, password);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: "560px", margin: "1.5rem auto" }}>
      <section className="card">
        <div className="toolbar">
          <h2 style={{ margin: 0 }}>Choose Role (Demo Mode)</h2>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setShowPasswordLogin((v) => !v)}
          >
            {showPasswordLogin ? "Hide Password Form" : "Account Login"}
          </button>
        </div>

        {error && (
          <div role="alert" className="alert-box alert-err">
            {error}
          </div>
        )}

        <div className="grid">
          {DEMO_ROLES.map((item) => (
            <button
              key={item.role}
              type="button"
              className="btn btn-secondary"
              style={{ justifyContent: "space-between", padding: "0.7rem 0.85rem" }}
              disabled={busy}
              onClick={() => void handleDemo(item.role)}
            >
              <span>
                <strong>{item.label}</strong>
                <div className="muted" style={{ fontSize: "0.74rem", textAlign: "left" }}>
                  {item.hint}
                </div>
              </span>
              <span>→</span>
            </button>
          ))}
        </div>

        {showPasswordLogin && (
          <form onSubmit={(e) => void handlePassword(e)} style={{ marginTop: "1rem", borderTop: "1px solid var(--border)", paddingTop: "0.85rem" }}>
            <div className="field">
              <label htmlFor="login-email">Email</label>
              <input id="login-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="login-password">Password</label>
              <input id="login-password" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button type="submit" className="btn" disabled={busy}>
              Sign In
            </button>
          </form>
        )}
      </section>
    </div>
  );
}
