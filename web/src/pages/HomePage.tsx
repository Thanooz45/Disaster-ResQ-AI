import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, CapabilitiesResponse, EventRecord, HealthResponse, ReadinessResponse } from "../api/client";
import { useAuth } from "../components/AuthContext";
import { badgeClassForValue, DataModeBadge, FreshnessBadge } from "../components/ProvenanceBadge";

export function HomePage() {
  const { user } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);
  const [events, setEvents] = useState<EventRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [h, r, c] = await Promise.all([api.health(), api.ready(), api.capabilities()]);
      setHealth(h);
      setReadiness(r);
      setCapabilities(c);
      if (user) {
        const ev = await api.listEvents();
        setEvents(ev.items);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "API unreachable.");
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      {error && (
        <div role="alert" className="alert-box alert-err">
          {error}
        </div>
      )}

      {!user && (
        <div className="card">
          <div className="toolbar" style={{ marginBottom: 0 }}>
            <div>
              <h2>Disaster Intelligence &amp; Response</h2>
              <p className="muted" style={{ margin: 0 }}>
                Sign in with a demo role to open the interactive satellite map, priority scoring, and cost planning.
              </p>
            </div>
            <Link to="/login" className="btn">
              Sign In
            </Link>
          </div>
        </div>
      )}

      {user && (
        <section className="card">
          <div className="toolbar">
            <h2>Active Events ({events.length})</h2>
            <div className="btn-group">
              <Link to="/events" className="btn btn-secondary">
                All Events
              </Link>
              <button type="button" className="btn btn-secondary" onClick={() => void load()} disabled={loading}>
                {loading ? "..." : "Refresh"}
              </button>
            </div>
          </div>

          {events.length === 0 ? (
            <p className="muted">No active events.</p>
          ) : (
            <div className="grid">
              {events.map((ev) => (
                <div key={ev.id} className="card" style={{ marginBottom: 0 }}>
                  <div className="toolbar" style={{ marginBottom: "0.4rem" }}>
                    <strong>{ev.name}</strong>
                    <span className={badgeClassForValue(ev.status)}>{ev.status}</span>
                  </div>
                  <div className="btn-group" style={{ marginBottom: "0.65rem" }}>
                    <DataModeBadge mode={ev.data_mode} />
                    <FreshnessBadge freshness={ev.freshness} />
                  </div>
                  <Link to={`/events/${ev.id}`} className="btn">
                    Open Map &amp; Flow →
                  </Link>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      <div className="grid">
        <div className="card">
          <div className="muted">API Status</div>
          <div className="stat-value" style={{ margin: "0.25rem 0" }}>
            {health ? health.status.toUpperCase() : "—"}
          </div>
          {health && <span className={badgeClassForValue(health.data_mode_default)}>{health.data_mode_default}</span>}
        </div>

        <div className="card">
          <div className="muted">Database Readiness</div>
          <div className="stat-value" style={{ margin: "0.25rem 0" }}>
            {readiness ? readiness.status.toUpperCase() : "—"}
          </div>
          {readiness && (
            <span className="muted">
              {readiness.checks.dialect ?? "db"} · {readiness.checks.postgis}
            </span>
          )}
        </div>
      </div>

      {capabilities && (
        <section className="card">
          <h3>System Capabilities</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Module</th>
                  <th scope="col">State</th>
                  <th scope="col">Note</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(capabilities).map(([name, info]) => (
                  <tr key={name}>
                    <td>
                      <code>{name}</code>
                    </td>
                    <td>
                      <span className={badgeClassForValue(info.state)}>{info.state}</span>
                    </td>
                    <td className="muted">{info.note ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
