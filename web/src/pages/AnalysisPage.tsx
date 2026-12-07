import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  AffectedAreaRecord,
  AnalysisJobRecord,
  api,
  DamageObservationRecord,
  EventRecord,
} from "../api/client";
import { useAuth } from "../components/AuthContext";
import { EventSubnav } from "../components/EventSubnav";
import { badgeClassForValue, DataModeBadge } from "../components/ProvenanceBadge";

export function AnalysisPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const { hasRole } = useAuth();
  const [event, setEvent] = useState<EventRecord | null>(null);
  const [jobs, setJobs] = useState<AnalysisJobRecord[]>([]);
  const [areas, setAreas] = useState<AffectedAreaRecord[]>([]);
  const [damageObs, setDamageObs] = useState<DamageObservationRecord[]>([]);
  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [editingArea, setEditingArea] = useState<AffectedAreaRecord | null>(null);
  const [editGeoJson, setEditGeoJson] = useState("");
  const [editNotes, setEditNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!eventId) return;
    const [ev, j, a, d] = await Promise.all([
      api.getEvent(eventId),
      api.listAnalysisJobs(eventId),
      api.listAffectedAreas(eventId),
      api.listDamageObservations(eventId),
    ]);
    setEvent(ev);
    setJobs(j.items);
    setAreas(a.items);
    setDamageObs(d.items);
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  const startJob = async (jobType: "flood_segmentation" | "damage_detection", allowDemo: boolean) => {
    if (!eventId) return;
    setError(null);
    try {
      await api.startAnalysisJob(eventId, {
        job_type: jobType,
        evidence_asset_ids: [],
        options: { allow_demo_fallback: allowDemo, sync: true },
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start analysis.");
    }
  };

  const reviewArea = async (areaId: string, action: "accept" | "reject") => {
    setError(null);
    try {
      await api.reviewAffectedArea(areaId, {
        action,
        notes: notesById[areaId] || (action === "accept" ? "Accepted" : ""),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review failed.");
    }
  };

  const submitEdit = async () => {
    if (!editingArea) return;
    setError(null);
    try {
      const parsed = JSON.parse(editGeoJson) as Record<string, unknown>;
      await api.reviewAffectedArea(editingArea.id, {
        action: "edit",
        edited_geometry: parsed,
        notes: editNotes || "Boundary edit",
      });
      setEditingArea(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed.");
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

      <section className="card">
        <div className="toolbar">
          <h3>Flood Detection Jobs ({jobs.length})</h3>
          {hasRole("analyst", "coordinator") && (
            <div className="btn-group">
              <button type="button" className="btn btn-sm" onClick={() => void startJob("flood_segmentation", true)}>
                Demo Flood Mask
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => void startJob("flood_segmentation", false)}>
                Check Flood Model
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => void startJob("damage_detection", true)}>
                Demo Damage (xView2)
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => void startJob("damage_detection", false)}>
                Check Damage Model
              </button>
            </div>
          )}
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Job</th>
                <th scope="col">Status</th>
                <th scope="col">Capability</th>
                <th scope="col">Note</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td>{j.job_type}</td>
                  <td>
                    <span className={badgeClassForValue(j.status)}>{j.status}</span>
                  </td>
                  <td>
                    <span className={badgeClassForValue(j.capability)}>{j.capability}</span>
                  </td>
                  <td className="muted">{j.message ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h3>Affected Areas ({areas.length})</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Sector</th>
                <th scope="col">Status</th>
                <th scope="col">Size</th>
                <th scope="col">Review</th>
              </tr>
            </thead>
            <tbody>
              {areas.map((a) => (
                <tr key={a.id}>
                  <td>
                    <strong>{a.name}</strong>
                    <div className="muted">{a.is_original_model_output ? "Original" : "Edited version"}</div>
                  </td>
                  <td>
                    <span className={badgeClassForValue(a.review_status)}>{a.review_status}</span>
                  </td>
                  <td>
                    {(a.area_m2 / 1_000_000).toFixed(2)} km² · <DataModeBadge mode={a.data_mode} />
                  </td>
                  <td>
                    {hasRole("analyst", "coordinator") && (
                      <div className="btn-group">
                        <input
                          type="text"
                          aria-label={`Review notes for ${a.name}`}
                          placeholder="Notes / reason"
                          value={notesById[a.id] ?? ""}
                          onChange={(e) => setNotesById({ ...notesById, [a.id]: e.target.value })}
                          style={{ width: "130px", padding: "0.25rem 0.4rem" }}
                        />
                        <button type="button" className="btn btn-sm" onClick={() => void reviewArea(a.id, "accept")}>
                          Accept
                        </button>
                        <button type="button" className="btn btn-danger btn-sm" onClick={() => void reviewArea(a.id, "reject")}>
                          Reject
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => {
                            setEditingArea(a);
                            setEditGeoJson(JSON.stringify(a.geometry, null, 2));
                            setEditNotes("");
                          }}
                        >
                          Edit
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {editingArea && (
        <section className="card">
          <h3>Edit Boundary: {editingArea.name}</h3>
          <div className="field">
            <label htmlFor="edit-geom">GeoJSON Polygon</label>
            <textarea id="edit-geom" rows={4} value={editGeoJson} onChange={(e) => setEditGeoJson(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="edit-notes">Reason</label>
            <input id="edit-notes" value={editNotes} onChange={(e) => setEditNotes(e.target.value)} />
          </div>
          <div className="btn-group">
            <button type="button" className="btn" onClick={() => void submitEdit()}>
              Save Edited Version
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => setEditingArea(null)}>
              Cancel
            </button>
          </div>
        </section>
      )}

      <section className="card">
        <h3>Building Damage Observations — xView2 ({damageObs.length})</h3>
        {damageObs.length === 0 ? (
          <p className="muted">No damage observations yet (requires evaluated xBD weights or Demo Damage trigger).</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Category</th>
                  <th scope="col">Severity</th>
                  <th scope="col">Review State</th>
                  <th scope="col">Model / Mode</th>
                  <th scope="col">Review</th>
                </tr>
              </thead>
              <tbody>
                {damageObs.map((d) => (
                  <tr key={d.id}>
                    <td>{d.category}</td>
                    <td>
                      <span className={badgeClassForValue(d.severity)}>{d.severity}</span>
                    </td>
                    <td>
                      <span className={badgeClassForValue(d.review_state)}>{d.review_state}</span>
                    </td>
                    <td>
                      <code>{d.model_version}</code> <DataModeBadge mode={d.data_mode} />
                    </td>
                    <td>
                      {hasRole("analyst", "coordinator") && (
                        <div className="btn-group">
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() => void api.reviewDamageObservation(d.id, "accept", "Verified").then(load)}
                          >
                            Accept
                          </button>
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => void api.reviewDamageObservation(d.id, "reject", "False positive").then(load)}
                          >
                            Reject
                          </button>
                        </div>
                      )}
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
