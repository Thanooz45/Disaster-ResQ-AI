import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, EventRecord, ImpactRecord, PriorityRecord, RiskRecord } from "../api/client";
import { useAuth } from "../components/AuthContext";
import { EventSubnav } from "../components/EventSubnav";
import { badgeClassForValue, DataModeBadge } from "../components/ProvenanceBadge";

export function PrioritiesPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const { hasRole } = useAuth();
  const [event, setEvent] = useState<EventRecord | null>(null);
  const [impacts, setImpacts] = useState<ImpactRecord[]>([]);
  const [risks, setRisks] = useState<RiskRecord[]>([]);
  const [priorities, setPriorities] = useState<PriorityRecord[]>([]);
  const [overrideTarget, setOverrideTarget] = useState<PriorityRecord | null>(null);
  const [newRank, setNewRank] = useState("");
  const [newScore, setNewScore] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!eventId) return;
    const [ev, imp, rk, pr] = await Promise.all([
      api.getEvent(eventId),
      api.listImpact(eventId),
      api.listRisk(eventId),
      api.listPriorities(eventId),
    ]);
    setEvent(ev);
    setImpacts(imp.items);
    setRisks(rk.items);
    setPriorities(pr.items);
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  const recomputeAll = async () => {
    if (!eventId) return;
    setError(null);
    try {
      await api.runImpact(eventId);
      await api.runRisk(eventId);
      await api.computePriorities(eventId);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compute.");
    }
  };

  const submitOverride = async () => {
    if (!overrideTarget) return;
    setError(null);
    try {
      await api.overridePriority(overrideTarget.id, {
        new_score: newScore ? Number(newScore) : null,
        new_rank: newRank ? Number(newRank) : null,
        reason: overrideReason,
      });
      setOverrideTarget(null);
      setOverrideReason("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Override failed.");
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
          <h3>Priority Ranking ({priorities.length})</h3>
          {hasRole("analyst", "coordinator") && (
            <button type="button" className="btn" onClick={() => void recomputeAll()}>
              Compute Exposure, Risk &amp; Priority
            </button>
          )}
        </div>

        {priorities.length === 0 ? (
          <p className="muted">Click &ldquo;Compute Exposure, Risk &amp; Priority&rdquo; to rank sectors.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Rank</th>
                  <th scope="col">Sector</th>
                  <th scope="col">Score</th>
                  <th scope="col">Coverage</th>
                  <th scope="col">Components</th>
                  <th scope="col">Override</th>
                </tr>
              </thead>
              <tbody>
                {priorities.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <strong>{p.is_overridden ? `${p.overridden_rank ?? p.rank}*` : p.rank ?? "—"}</strong>
                    </td>
                    <td>
                      <strong>{p.area_name || p.area_id.slice(0, 8)}</strong>{" "}
                      <span className={badgeClassForValue(p.status)}>{p.status}</span> <DataModeBadge mode={p.data_mode} />
                    </td>
                    <td>
                      <strong>{p.is_overridden ? `${p.overridden_score ?? p.score}*` : p.score ?? "UNSCORED"}</strong>
                    </td>
                    <td>{Math.round(p.coverage * 100)}%</td>
                    <td className="muted">
                      {Object.entries(p.components)
                        .map(([k, c]) => `${k.split("_")[0]}:${c.known ? c.score : "?"}`)
                        .join(" · ")}
                    </td>
                    <td>
                      {hasRole("coordinator", "approver") && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => {
                            setOverrideTarget(p);
                            setNewScore(String(p.score ?? ""));
                            setNewRank(String(p.rank ?? ""));
                            setOverrideReason("");
                          }}
                        >
                          Override
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {overrideTarget && (
        <section className="card">
          <h3>Override: {overrideTarget.area_name}</h3>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="ov-rank">Rank</label>
              <input id="ov-rank" type="number" min={1} value={newRank} onChange={(e) => setNewRank(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="ov-score">Score (0–100)</label>
              <input id="ov-score" type="number" min={0} max={100} step="0.1" value={newScore} onChange={(e) => setNewScore(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="ov-reason">Reason</label>
              <input id="ov-reason" required value={overrideReason} onChange={(e) => setOverrideReason(e.target.value)} />
            </div>
          </div>
          <div className="btn-group">
            <button type="button" className="btn" onClick={() => void submitOverride()}>
              Save Override
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => setOverrideTarget(null)}>
              Cancel
            </button>
          </div>
        </section>
      )}

      <div className="grid-2">
        <section className="card">
          <h3>Exposure Estimates ({impacts.length})</h3>
          {impacts.map((imp) => (
            <div key={imp.id} style={{ padding: "0.35rem 0", borderBottom: "1px solid var(--surface-muted)" }}>
              <strong>Pop: {imp.population_estimate ?? "Unknown"}</strong> · Facilities:{" "}
              {imp.facility_counts ? JSON.stringify(imp.facility_counts) : "Unknown"}
              <div className="muted">{imp.calculation_method}</div>
            </div>
          ))}
        </section>

        <section className="card">
          <h3>Baseline Risk ({risks.length})</h3>
          {risks.map((r) => (
            <div key={r.id} style={{ padding: "0.35rem 0", borderBottom: "1px solid var(--surface-muted)" }}>
              <span className={badgeClassForValue(r.category)}>{r.category}</span> <strong>{r.score ?? "Unknown"}</strong>{" "}
              <span className="muted">· {r.model_version}</span>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
