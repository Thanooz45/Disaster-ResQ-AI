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
        <section className="home-hero">
          <div className="hero-copy">
            <span className="eyebrow">Disaster intelligence workspace</span>
            <h2>From incident evidence to coordinated action.</h2>
            <p>
              Map hazards, review observations and prepare resource plans with every
              recommendation kept under human control.
            </p>
            <div className="hero-actions">
              <Link to="/login" className="btn">Open demo workspace</Link>
              <span className="hero-safe">Simulation data · Human approval required</span>
            </div>
          </div>
          <div className="hero-metrics" aria-label="Platform safeguards">
            <div><strong>5</strong><span>Hazard types</span></div>
            <div><strong>6</strong><span>Map groups</span></div>
            <div><strong>4</strong><span>Operational roles</span></div>
          </div>
        </section>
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
                <div key={ev.id} className="event-card">
                  <div className="event-card-heading">
                    <strong>{ev.name}</strong>
                    <span className={badgeClassForValue(ev.status)}>{ev.status}</span>
                  </div>
                  <div className="event-card-meta">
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
