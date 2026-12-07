import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  AffectedAreaRecord,
  api,
  AssignmentRecord,
  EventRecord,
  RouteRecord,
  TaskRecord,
  TeamRecord,
} from "../api/client";
import { useAuth } from "../components/AuthContext";
import { EventSubnav } from "../components/EventSubnav";
import { badgeClassForValue, FreshnessBadge } from "../components/ProvenanceBadge";

export function CoordinationPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const { hasRole } = useAuth();
  const [event, setEvent] = useState<EventRecord | null>(null);
  const [teams, setTeams] = useState<TeamRecord[]>([]);
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [areas, setAreas] = useState<AffectedAreaRecord[]>([]);
  const [assignments, setAssignments] = useState<AssignmentRecord[]>([]);
  const [routes, setRoutes] = useState<RouteRecord[]>([]);
  const [uncovered, setUncovered] = useState<Array<{ task_id: string; title: string; exclusions: Array<{ callsign: string; reason: string }> }>>([]);
  const [decisionReason, setDecisionReason] = useState<Record<string, string>>({});
  const [showTeamForm, setShowTeamForm] = useState(false);
  const [showTaskForm, setShowTaskForm] = useState(false);
  const [taskTitle, setTaskTitle] = useState("");
  const [taskAreaId, setTaskAreaId] = useState("");
  const [taskCap, setTaskCap] = useState("water_rescue");
  const [teamCallsign, setTeamCallsign] = useState("");
  const [teamName, setTeamName] = useState("");
  const [teamCap, setTeamCap] = useState("water_rescue");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!eventId) return;
    const [ev, tm, tk, asg, rt, ar] = await Promise.all([
      api.getEvent(eventId),
      api.listTeams(),
      api.listTasks(eventId),
      api.listAssignments(eventId),
      api.listRoutes(eventId),
      api.listAffectedAreas(eventId),
    ]);
    setEvent(ev);
    setTeams(tm.items);
    setTasks(tk.items);
    setAssignments(asg.items);
    setRoutes(rt.items);
    setAreas(ar.items);
    if (ar.items.length > 0 && !taskAreaId) setTaskAreaId(ar.items[0].id);
  }, [eventId, taskAreaId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handlePropose = async () => {
    if (!eventId) return;
    setError(null);
    try {
      const res = await api.proposeAssignments(eventId, { auto_select: true });
      setUncovered(res.uncovered_tasks);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Proposal failed.");
    }
  };

  const handleDecision = async (a: AssignmentRecord, approve: boolean) => {
    setError(null);
    const reason = decisionReason[a.id] || (approve ? "Approved coordination intent" : "Declined");
    try {
      if (approve) {
        await api.approveAssignment(a.id, a.version, reason);
      } else {
        await api.declineAssignment(a.id, a.version, reason);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Decision failed.");
    }
  };

  const handleCreateTask = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventId || !taskAreaId) return;
    setError(null);
    try {
      await api.createTask(eventId, {
        area_id: taskAreaId,
        task_type: taskCap,
        title: taskTitle,
        priority: 2,
        required_capability: taskCap,
        required_people: 2,
      });
      setTaskTitle("");
      setShowTaskForm(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Task creation failed.");
    }
  };

  const handleCreateTeam = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.createTeam({
        name: teamName,
        callsign: teamCallsign,
        capabilities: [teamCap],
        capacity: 4,
        base_geometry: { type: "Point", coordinates: [77.585, 12.97] },
      });
      setTeamName("");
      setTeamCallsign("");
      setShowTeamForm(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Team creation failed.");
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
          <h3>Assignment Proposals ({assignments.length})</h3>
          {hasRole("coordinator") && (
            <button type="button" className="btn" onClick={() => void handlePropose()}>
              Generate Proposals
            </button>
          )}
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Team → Task</th>
                <th scope="col">Status</th>
                <th scope="col">Rationale</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {assignments.map((a) => (
                <tr key={a.id}>
                  <td>
                    <strong>{a.team_callsign}</strong> → {a.task_title}
                  </td>
                  <td>
                    <span className={badgeClassForValue(a.status)}>{a.status}</span>
                  </td>
                  <td className="muted">{a.rationale}</td>
                  <td>
                    <div className="btn-group">
                      {a.status === "proposed" && hasRole("approver") && (
                        <>
                          <input
                            type="text"
                            aria-label={`Decision reason for ${a.team_callsign}`}
                            placeholder="Reason"
                            value={decisionReason[a.id] ?? ""}
                            onChange={(e) => setDecisionReason({ ...decisionReason, [a.id]: e.target.value })}
                            style={{ width: "110px", padding: "0.25rem 0.4rem" }}
                          />
                          <button type="button" className="btn btn-sm" onClick={() => void handleDecision(a, true)}>
                            Approve
                          </button>
                          <button type="button" className="btn btn-danger btn-sm" onClick={() => void handleDecision(a, false)}>
                            Decline
                          </button>
                        </>
                      )}
                      {hasRole("coordinator") && (
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => void api.suggestRoute(a.id).then(load)}>
                          Suggest Route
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

      {uncovered.length > 0 && (
        <section className="card">
          <h3>Uncovered Tasks</h3>
          {uncovered.map((u) => (
            <div key={u.task_id} className="muted">
              <strong>{u.title}:</strong> {u.exclusions.map((e) => `${e.callsign} (${e.reason})`).join("; ")}
            </div>
          ))}
        </section>
      )}

      <section className="card">
        <h3>Routes ({routes.length})</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Provider</th>
                <th scope="col">Distance / ETA</th>
                <th scope="col">Status &amp; Caveat</th>
                <th scope="col">Verify</th>
              </tr>
            </thead>
            <tbody>
              {routes.map((r) => (
                <tr key={r.id}>
                  <td>
                    <code>{r.provider}</code>
                  </td>
                  <td>{r.distance_m !== null ? `${r.distance_m} m · ${r.eta_minutes} min` : "Unavailable"}</td>
                  <td>
                    <span className={badgeClassForValue(r.review_status)}>{r.review_status}</span>{" "}
                    <span className="muted">Verify locally; safety not certified</span>
                  </td>
                  <td>
                    {r.review_status === "pending_verification" && hasRole("coordinator", "approver") && (
                      <div className="btn-group">
                        <button type="button" className="btn btn-sm" onClick={() => void api.verifyRoute(r.id, "verified").then(load)}>
                          Verify
                        </button>
                        <button type="button" className="btn btn-danger btn-sm" onClick={() => void api.verifyRoute(r.id, "rejected").then(load)}>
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
      </section>

      <div className="grid-2">
        <section className="card">
          <div className="toolbar">
            <h3>Teams ({teams.length})</h3>
            {hasRole("coordinator") && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowTeamForm((v) => !v)}>
                {showTeamForm ? "Close" : "+ Team"}
              </button>
            )}
          </div>
          {showTeamForm && (
            <form onSubmit={(e) => void handleCreateTeam(e)} style={{ marginBottom: "0.75rem" }}>
              <div className="form-grid">
                <div className="field">
                  <label htmlFor="tm-callsign">Callsign</label>
                  <input id="tm-callsign" required value={teamCallsign} onChange={(e) => setTeamCallsign(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="tm-name">Name</label>
                  <input id="tm-name" required value={teamName} onChange={(e) => setTeamName(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="tm-cap">Capability</label>
                  <input id="tm-cap" required value={teamCap} onChange={(e) => setTeamCap(e.target.value)} />
                </div>
              </div>
              <button type="submit" className="btn btn-sm">
                Save Team
              </button>
            </form>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Callsign</th>
                  <th scope="col">Status</th>
                  <th scope="col">Contact</th>
                </tr>
              </thead>
              <tbody>
                {teams.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <strong>{t.callsign}</strong>
                      <div className="muted">{t.capabilities.join(", ")}</div>
                    </td>
                    <td>
                      <span className={badgeClassForValue(t.status)}>{t.status}</span>{" "}
                      <FreshnessBadge freshness={t.location_freshness} />
                    </td>
                    <td>
                      <code>{t.contact_ref ?? "[RESTRICTED]"}</code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card">
          <div className="toolbar">
            <h3>Tasks ({tasks.length})</h3>
            {hasRole("coordinator") && areas.length > 0 && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowTaskForm((v) => !v)}>
                {showTaskForm ? "Close" : "+ Task"}
              </button>
            )}
          </div>
          {showTaskForm && (
            <form onSubmit={(e) => void handleCreateTask(e)} style={{ marginBottom: "0.75rem" }}>
              <div className="form-grid">
                <div className="field">
                  <label htmlFor="tk-title">Title</label>
                  <input id="tk-title" required value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="tk-area">Sector</label>
                  <select id="tk-area" value={taskAreaId} onChange={(e) => setTaskAreaId(e.target.value)}>
                    {areas.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="tk-cap">Capability</label>
                  <input id="tk-cap" required value={taskCap} onChange={(e) => setTaskCap(e.target.value)} />
                </div>
              </div>
              <button type="submit" className="btn btn-sm">
                Save Task
              </button>
            </form>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Task</th>
                  <th scope="col">Capability</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((t) => (
                  <tr key={t.id}>
                    <td>{t.title}</td>
                    <td>
                      <code>{t.required_capability}</code>
                    </td>
                    <td>
                      <span className={badgeClassForValue(t.status)}>{t.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
