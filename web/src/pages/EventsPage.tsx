import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, EventRecord } from "../api/client";
import { useAuth } from "../components/AuthContext";
import { badgeClassForValue, DataModeBadge, FreshnessBadge } from "../components/ProvenanceBadge";

const DEFAULT_AOI = JSON.stringify(
  {
    type: "Polygon",
    coordinates: [
      [
        [77.58, 12.96],
        [77.62, 12.96],
        [77.62, 12.99],
        [77.58, 12.99],
        [77.58, 12.96],
      ],
    ],
  },
  null,
  2
);

export function EventsPage() {
  const { hasRole } = useAuth();
  const [events, setEvents] = useState<EventRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [showIdmc, setShowIdmc] = useState(false);
  const [idmcQuery, setIdmcQuery] = useState("");
  const [idmcEvents, setIdmcEvents] = useState<
    Array<{ source_event_id: string; name: string; observed_at: string; reported_displacement_figure: number; locations: string[] }>
  >([]);

  const [name, setName] = useState("");
  const [hazardType, setHazardType] = useState("flood");
  const [status, setStatus] = useState("active");
  const [dataMode, setDataMode] = useState("demo");
  const [sourceName, setSourceName] = useState("coordinator_entry");
  const [description, setDescription] = useState("");
  const [aoiJson, setAoiJson] = useState(DEFAULT_AOI);
  const [formError, setFormError] = useState<string | null>(null);
  const [formSuccess, setFormSuccess] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [editing, setEditing] = useState<EventRecord | null>(null);
  const [editName, setEditName] = useState("");
  const [editStatus, setEditStatus] = useState("active");
  const [editDesc, setEditDesc] = useState("");
  const [editError, setEditError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listEvents();
      setEvents(res.items);
      if (res.items.length === 0) setShowCreate(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load events.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setFormSuccess(null);
    let parsedAoi: unknown;
    try {
      parsedAoi = JSON.parse(aoiJson);
    } catch {
      setFormError("Area of Interest must be valid GeoJSON.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await api.createEvent({
        name,
        hazard_type: hazardType,
        status,
        data_mode: dataMode,
        source_name: sourceName,
        description,
        area_of_interest: parsedAoi,
        started_at: new Date().toISOString(),
        observed_at: new Date().toISOString(),
      });
      setFormSuccess(`Created "${created.name}".`);
      setName("");
      setDescription("");
      setShowCreate(false);
      await load();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to create event.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleUpdate = async (e: FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setEditError(null);
    try {
      await api.updateEvent(editing.id, {
        name: editName,
        status: editStatus,
        description: editDesc,
        version: editing.version,
      });
      setEditing(null);
      await load();
    } catch (err) {
      setEditError(err instanceof Error ? err.message : "Failed to update event.");
    }
  };

  const loadIdmc = async (q?: string) => {
    try {
      const res = await api.listIdmcEvents(q);
      setIdmcEvents(res.items);
    } catch {
      setIdmcEvents([]);
    }
  };

  return (
    <div className="page-shell">
      <div className="page-heading">
        <div>
          <span className="eyebrow">Operational scenarios</span>
          <h2>Events & simulations</h2>
        </div>
        {hasRole("analyst", "coordinator") && (
          <div className="btn-group">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                const next = !showIdmc;
                setShowIdmc(next);
                if (next) void loadIdmc(idmcQuery);
              }}
            >
              {showIdmc ? "Close IDMC" : "Import IDMC Flood Event"}
            </button>
            <button type="button" className="btn" onClick={() => setShowCreate((v) => !v)}>
              {showCreate ? "Close Form" : "+ New Event"}
            </button>
          </div>
        )}
      </div>

      {showIdmc && hasRole("analyst", "coordinator") && (
        <section className="card">
          <div className="toolbar">
            <h3>IDMC India Flood Events (datasets/raw)</h3>
            <div className="btn-group">
              <input
                type="text"
                aria-label="Search IDMC events"
                placeholder="Search state or event..."
                value={idmcQuery}
                onChange={(e) => {
                  setIdmcQuery(e.target.value);
                  void loadIdmc(e.target.value);
                }}
              />
            </div>
          </div>
          <div className="table-wrap" style={{ maxHeight: "240px", overflowY: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th scope="col">Event</th>
                  <th scope="col">Locations</th>
                  <th scope="col">Displaced (Ref)</th>
                  <th scope="col">Import</th>
                </tr>
              </thead>
              <tbody>
                {idmcEvents.slice(0, 15).map((item) => (
                  <tr key={item.source_event_id}>
                    <td>{item.name}</td>
                    <td className="muted">{item.locations.join(", ")}</td>
                    <td>{item.reported_displacement_figure}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() =>
                          void api.importIdmcEvent(item.source_event_id).then(() => {
                            setShowIdmc(false);
                            return load();
                          })
                        }
                      >
                        Import
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {error && (
        <div role="alert" className="alert-box alert-err">
          {error}
        </div>
      )}

      {showCreate && hasRole("analyst", "coordinator") && (
        <section className="card" aria-labelledby="create-event-heading">
          <h3 id="create-event-heading">Create Disaster Simulation</h3>
          {formError && (
            <div role="alert" className="alert-box alert-err">
              {formError}
            </div>
          )}
          {formSuccess && (
            <div role="status" className="alert-box alert-ok">
              {formSuccess}
            </div>
          )}
          <form onSubmit={(e) => void handleCreate(e)}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="ev-name">Event Name</label>
                <input id="ev-name" required value={name} onChange={(e) => setName(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="ev-status">Status</label>
                <select id="ev-status" value={status} onChange={(e) => setStatus(e.target.value)}>
                  <option value="draft">draft</option>
                  <option value="active">active</option>
                  <option value="contained">contained</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="ev-hazard">Hazard</label>
                <select id="ev-hazard" value={hazardType} onChange={(e) => setHazardType(e.target.value)}>
                  <option value="flood">Flood</option>
                  <option value="cyclone">Cyclone</option>
                  <option value="earthquake">Earthquake</option>
                  <option value="landslide">Landslide</option>
                  <option value="wildfire">Wildfire</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="ev-mode">Data Mode</label>
                <select id="ev-mode" value={dataMode} onChange={(e) => setDataMode(e.target.value)}>
                  <option value="demo">demo</option>
                  <option value="uploaded">uploaded</option>
                  <option value="operational">operational</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="ev-source">Source</label>
                <input id="ev-source" required value={sourceName} onChange={(e) => setSourceName(e.target.value)} />
              </div>
            </div>
            <div className="field">
              <label htmlFor="ev-desc">Description</label>
              <input id="ev-desc" value={description} onChange={(e) => setDescription(e.target.value)} />
            </div>
            <details style={{ marginBottom: "0.75rem" }}>
              <summary className="muted" style={{ cursor: "pointer" }}>
                AOI GeoJSON (EPSG:4326)
              </summary>
              <div className="field" style={{ marginTop: "0.4rem" }}>
                <label htmlFor="ev-aoi">Polygon JSON</label>
                <textarea id="ev-aoi" rows={4} value={aoiJson} onChange={(e) => setAoiJson(e.target.value)} />
              </div>
            </details>
            <button type="submit" className="btn" disabled={submitting}>
              {submitting ? "Creating..." : "Create Event"}
            </button>
          </form>
        </section>
      )}

      {editing && (
        <section className="card" aria-labelledby="edit-event-heading">
          <h3 id="edit-event-heading">
            Edit: {editing.name} (v{editing.version})
          </h3>
          {editError && (
            <div role="alert" className="alert-box alert-err">
              {editError}
            </div>
          )}
          <form onSubmit={(e) => void handleUpdate(e)}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="ed-name">Event Name</label>
                <input id="ed-name" required value={editName} onChange={(e) => setEditName(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="ed-status">Status</label>
                <select id="ed-status" value={editStatus} onChange={(e) => setEditStatus(e.target.value)}>
                  <option value="draft">draft</option>
                  <option value="active">active</option>
                  <option value="contained">contained</option>
                  <option value="closed">closed</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="ed-desc">Description</label>
                <input id="ed-desc" value={editDesc} onChange={(e) => setEditDesc(e.target.value)} />
              </div>
            </div>
            <div className="btn-group">
              <button type="submit" className="btn">
                Save
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => setEditing(null)}>
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card">
        {loading ? (
          <p className="muted">Loading...</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Event</th>
                  <th scope="col">Status</th>
                  <th scope="col">Mode / Freshness</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td>
                      <strong>{ev.name}</strong>
                    </td>
                    <td>
                      <span className={badgeClassForValue(ev.status)}>{ev.status}</span>
                    </td>
                    <td>
                      <DataModeBadge mode={ev.data_mode} /> <FreshnessBadge freshness={ev.freshness} />
                    </td>
                    <td>
                      <div className="btn-group">
                        <Link to={`/events/${ev.id}`} className="btn btn-sm">
                          Open →
                        </Link>
                        {hasRole("analyst", "coordinator") && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => {
                              setEditing(ev);
                              setEditName(ev.name);
                              setEditStatus(ev.status);
                              setEditDesc(ev.description ?? "");
                              setEditError(null);
                            }}
                          >
                            Edit
                          </button>
                        )}
                        {hasRole("coordinator") && ev.status !== "archived" && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => void api.archiveEvent(ev.id).then(load)}
                          >
                            Archive
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
