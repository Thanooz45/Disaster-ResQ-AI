import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { AlertRecord, api, EventRecord, ObservationRecord, WeatherFeedResponse } from "../api/client";
import { useAuth } from "../components/AuthContext";
import { EventSubnav } from "../components/EventSubnav";
import { badgeClassForValue, DataModeBadge, FreshnessBadge } from "../components/ProvenanceBadge";

export function AlertsPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const { hasRole } = useAuth();
  const [event, setEvent] = useState<EventRecord | null>(null);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [observations, setObservations] = useState<ObservationRecord[]>([]);
  const [weatherFeed, setWeatherFeed] = useState<WeatherFeedResponse | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);
  const [showDraftForm, setShowDraftForm] = useState(false);
  const [showObsForm, setShowObsForm] = useState(false);
  const [confirmTarget, setConfirmTarget] = useState<AlertRecord | null>(null);
  const [confirmPhrase, setConfirmPhrase] = useState("");
  const [title, setTitle] = useState("");
  const [audience, setAudience] = useState("Sector A Residents (Demo)");
  const [body, setBody] = useState("");
  const [obsType, setObsType] = useState("water_level");
  const [obsVal, setObsVal] = useState("1.5");
  const [obsUnit, setObsUnit] = useState("m");
  const [obsNotes, setObsNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!eventId) return;
    const [ev, al, obs, wx] = await Promise.all([
      api.getEvent(eventId),
      api.listAlerts(eventId),
      api.listObservations(eventId),
      api.getWeather(eventId),
    ]);
    setEvent(ev);
    setAlerts(al.items);
    setObservations(obs.items);
    setWeatherFeed(wx);
    setLastUpdatedAt(obs.last_updated_at);
  }, [eventId]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => {
      void load();
    }, 30_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const handleDraft = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventId) return;
    setError(null);
    try {
      await api.createAlert(eventId, {
        audience,
        channel: "mock_outbox",
        language: "en",
        title,
        body,
        source_facts: ["Reviewed event facts"],
        data_mode: event?.data_mode ?? "demo",
        expires_at: new Date(Date.now() + 12 * 3600 * 1000).toISOString(),
      });
      setTitle("");
      setBody("");
      setShowDraftForm(false);
      setSuccess("Draft created.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create draft.");
    }
  };

  const handleSend = async () => {
    if (!confirmTarget) return;
    setError(null);
    try {
      const updated = await api.sendAlert(confirmTarget.id, {
        idempotency_key: `ui-send-${confirmTarget.id}-${Date.now()}`,
        confirm_send: true,
        confirmation_phrase: confirmPhrase,
      });
      setConfirmTarget(null);
      setConfirmPhrase("");
      setSuccess(`Recorded in ${updated.provider_mode} outbox.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Send failed.");
    }
  };

  const handleObs = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventId) return;
    setError(null);
    try {
      await api.createObservation(eventId, {
        observation_type: obsType,
        geometry: { type: "Point", coordinates: [77.588, 12.966] },
        value: obsVal ? Number(obsVal) : null,
        unit: obsUnit || null,
        notes: obsNotes,
        source_name: "field_report",
        data_mode: event?.data_mode ?? "demo",
      });
      setObsNotes("");
      setShowObsForm(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Observation failed.");
    }
  };

  return (
    <div>
      <EventSubnav event={event} />

      {error && (
        <div role="alert" className="alert-box alert-err">
          {error}
        </div>
      )}
      {success && (
        <div role="status" className="alert-box alert-ok">
          {success}
        </div>
      )}

      {weatherFeed && (
        <section className="card">
          <div className="toolbar" style={{ marginBottom: "0.4rem" }}>
            <div className="btn-group">
              <h3 style={{ margin: 0 }}>Weather Feed ({weatherFeed.provider})</h3>
              <span className={badgeClassForValue(weatherFeed.status)}>{weatherFeed.status}</span>
              {weatherFeed.weather && <DataModeBadge mode={weatherFeed.weather.data_mode} />}
              {weatherFeed.weather && <FreshnessBadge freshness={weatherFeed.weather.freshness} />}
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => void load()}>
              Refresh Weather
            </button>
          </div>
          {weatherFeed.weather ? (
            <div className="btn-group">
              <span>
                Rain: <strong>{weatherFeed.weather.rain_mm ?? weatherFeed.weather.precipitation_mm ?? "—"} mm</strong>
              </span>
              <span>
                24h Forecast: <strong>{weatherFeed.weather.precipitation_24h_forecast_mm ?? "—"} mm</strong>
              </span>
              <span>
                Temp: <strong>{weatherFeed.weather.temperature_c ?? "—"} °C</strong>
              </span>
              <span>
                Wind: <strong>{weatherFeed.weather.wind_speed_kmh ?? "—"} km/h</strong>
              </span>
              <span className="muted">({weatherFeed.weather.source_name})</span>
            </div>
          ) : (
            <p className="muted" style={{ margin: 0 }}>
              {weatherFeed.error ?? "Weather feed unavailable."}
            </p>
          )}
        </section>
      )}

      <section className="card">
        <div className="toolbar">
          <h3>Alerts ({alerts.length})</h3>
          <div className="btn-group">
            <span className="muted">Polled {lastUpdatedAt ? new Date(lastUpdatedAt).toLocaleTimeString() : "—"}</span>
            {hasRole("coordinator") && (
              <button type="button" className="btn btn-sm" onClick={() => setShowDraftForm((v) => !v)}>
                {showDraftForm ? "Close" : "+ Draft Alert"}
              </button>
            )}
          </div>
        </div>

        {showDraftForm && (
          <form onSubmit={(e) => void handleDraft(e)} style={{ marginBottom: "0.85rem" }}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="al-title">Title</label>
                <input id="al-title" required value={title} onChange={(e) => setTitle(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="al-aud">Audience</label>
                <input id="al-aud" required value={audience} onChange={(e) => setAudience(e.target.value)} />
              </div>
            </div>
            <div className="field">
              <label htmlFor="al-body">Message</label>
              <textarea id="al-body" rows={2} required value={body} onChange={(e) => setBody(e.target.value)} />
            </div>
            <button type="submit" className="btn btn-sm">
              Save Draft
            </button>
          </form>
        )}

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Alert</th>
                <th scope="col">Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {alerts.map((a) => (
                <tr key={a.id}>
                  <td>
                    <strong>{a.title}</strong> <DataModeBadge mode={a.data_mode} />
                    <div className="muted">{a.body}</div>
                  </td>
                  <td>
                    <span className={badgeClassForValue(a.status)}>{a.status}</span>{" "}
                    <span className="badge badge-warn">{a.provider_mode}</span>
                  </td>
                  <td>
                    <div className="btn-group">
                      {a.status === "draft" && hasRole("approver") && (
                        <button type="button" className="btn btn-sm" onClick={() => void api.approveAlert(a.id).then(load)}>
                          Approve
                        </button>
                      )}
                      {a.status === "approved" && hasRole("approver") && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => {
                            setConfirmTarget(a);
                            setConfirmPhrase("");
                          }}
                        >
                          Send
                        </button>
                      )}
                      {a.status !== "cancelled" && hasRole("coordinator", "approver") && (
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => void api.cancelAlert(a.id).then(load)}>
                          Cancel
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {confirmTarget && (
        <section className="card" role="dialog" aria-labelledby="confirm-send-heading">
          <h3 id="confirm-send-heading">Confirm Send ({confirmTarget.provider_mode})</h3>
          <div className="field">
            <label htmlFor="confirm-phrase">Type CONFIRM SEND</label>
            <input id="confirm-phrase" value={confirmPhrase} onChange={(e) => setConfirmPhrase(e.target.value)} placeholder="CONFIRM SEND" />
          </div>
          <div className="btn-group">
            <button type="button" className="btn btn-sm" onClick={() => void handleSend()}>
              Confirm
            </button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmTarget(null)}>
              Cancel
            </button>
          </div>
        </section>
      )}

      <section className="card">
        <div className="toolbar">
          <h3>Observations ({observations.length})</h3>
          {hasRole("analyst", "coordinator") && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowObsForm((v) => !v)}>
              {showObsForm ? "Close" : "+ Observation"}
            </button>
          )}
        </div>

        {showObsForm && (
          <form onSubmit={(e) => void handleObs(e)} style={{ marginBottom: "0.75rem" }}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="obs-type">Type</label>
                <select id="obs-type" value={obsType} onChange={(e) => setObsType(e.target.value)}>
                  <option value="water_level">water_level</option>
                  <option value="road_closure">road_closure</option>
                  <option value="rainfall">rainfall</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="obs-val">Value</label>
                <input id="obs-val" type="number" step="0.01" value={obsVal} onChange={(e) => setObsVal(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="obs-unit">Unit</label>
                <input id="obs-unit" value={obsUnit} onChange={(e) => setObsUnit(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="obs-notes">Notes</label>
                <input id="obs-notes" required value={obsNotes} onChange={(e) => setObsNotes(e.target.value)} />
              </div>
            </div>
            <button type="submit" className="btn btn-sm">
              Save
            </button>
          </form>
        )}

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Type</th>
                <th scope="col">Value</th>
                <th scope="col">Notes</th>
                <th scope="col">Freshness</th>
              </tr>
            </thead>
            <tbody>
              {observations.map((o) => (
                <tr key={o.id}>
                  <td>
                    <code>{o.observation_type}</code>
                  </td>
                  <td>
                    {o.value ?? "—"} {o.unit ?? ""}
                  </td>
                  <td className="muted">{o.notes}</td>
                  <td>
                    <DataModeBadge mode={o.data_mode} /> <FreshnessBadge freshness={o.freshness} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
