import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../components/AuthContext";

const DEMO_ROLES = [
  { role: "data_analyst", label: "Data Analyst", hint: "Ingest evidence and prepare model findings", icon: "DA" },
  { role: "disaster_management_officer", label: "Disaster Officer", hint: "Review evidence and approve response plans", icon: "DO" },
  { role: "rescue_team", label: "Rescue Team", hint: "Receive approved tasks and submit field updates", icon: "RT" },
  { role: "admin", label: "Administrator", hint: "Manage accounts, sources and system access", icon: "AD" },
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
    <div className="auth-layout">
      <section className="auth-intro">
        <span className="eyebrow">Secure decision workspace</span>
        <h2>Disaster response planning, with human authority.</h2>
        <p>
          Review evidence, coordinate resources and route teams through a clearly labeled
          simulation or monitoring workflow.
        </p>
        <div className="auth-safeguard">
          <span className="status-dot" />
          No autonomous dispatch or safety certification
        </div>
      </section>

      <section className="auth-card">
        <div className="auth-card-header">
          <div>
            <span className="eyebrow">Demo access</span>
            <h3>Choose a role</h3>
          </div>
          <span className="demo-chip">SIMULATION</span>
        </div>

        {error && (
          <div role="alert" className="alert-box alert-err">
            {error}
          </div>
        )}

        <div className="role-list">
          {DEMO_ROLES.map((item) => (
            <button
              key={item.role}
              type="button"
              className="role-card"
              disabled={busy}
              onClick={() => void handleDemo(item.role)}
            >
              <span className="role-icon">{item.icon}</span>
              <span className="role-copy">
                <strong>{item.label}</strong>
                <small>{item.hint}</small>
              </span>
              <span className="role-arrow" aria-hidden="true">→</span>
            </button>
          ))}
        </div>

        <button
          type="button"
          className="account-toggle"
          onClick={() => setShowPasswordLogin((v) => !v)}
        >
          {showPasswordLogin ? "Hide account login" : "Use account credentials"}
        </button>

        {showPasswordLogin && (
          <form onSubmit={(e) => void handlePassword(e)} className="account-form">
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
