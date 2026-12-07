import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  AffectedAreaRecord,
  api,
  DemandRecord,
  EventRecord,
  InventoryRecord,
  OptimisationRunRecord,
  ResourceTypeRecord,
} from "../api/client";
import { useAuth } from "../components/AuthContext";
import { EventSubnav } from "../components/EventSubnav";
import { badgeClassForValue, DataModeBadge } from "../components/ProvenanceBadge";

export function PlanningPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const { hasRole } = useAuth();
  const [event, setEvent] = useState<EventRecord | null>(null);
  const [inventory, setInventory] = useState<InventoryRecord[]>([]);
  const [demands, setDemands] = useState<DemandRecord[]>([]);
  const [areas, setAreas] = useState<AffectedAreaRecord[]>([]);
  const [resources, setResources] = useState<ResourceTypeRecord[]>([]);
  const [runs, setRuns] = useState<OptimisationRunRecord[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [compareRunId, setCompareRunId] = useState<string | null>(null);
  const [showDemandForm, setShowDemandForm] = useState(false);

  const [demandAreaId, setDemandAreaId] = useState("");
  const [demandResourceId, setDemandResourceId] = useState("");
  const [demandQty, setDemandQty] = useState("50");
  const [demandWeight, setDemandWeight] = useState("1.0");
  const [scenarioName, setScenarioName] = useState("OR-Tools Plan");
  const [budget, setBudget] = useState("450000");
  const [algorithm, setAlgorithm] = useState("ortools_min_cost");
  const [allowUnmet, setAllowUnmet] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!eventId) return;
    const [ev, inv, dem, r, ar, rt] = await Promise.all([
      api.getEvent(eventId),
      api.listInventory(),
      api.listDemands(eventId),
      api.listOptimisationRuns(eventId),
      api.listAffectedAreas(eventId),
      api.listResourceTypes(),
    ]);
    setEvent(ev);
    setInventory(inv.items);
    setDemands(dem.items);
    setRuns(r.items);
    setAreas(ar.items);
    setResources(rt.items);
    if (ar.items.length > 0 && !demandAreaId) setDemandAreaId(ar.items[0].id);
    if (rt.items.length > 0 && !demandResourceId) setDemandResourceId(rt.items[0].id);
    if (r.items.length > 0 && !selectedRunId) setSelectedRunId(r.items[0].id);
  }, [eventId, selectedRunId, demandAreaId, demandResourceId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAddDemand = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventId || !demandAreaId || !demandResourceId) return;
    setError(null);
    try {
      await api.createDemand(eventId, {
        area_id: demandAreaId,
        resource_type_id: demandResourceId,
        requested_quantity: Number(demandQty),
        priority_weight: Number(demandWeight),
      });
      setShowDemandForm(false);
      setSuccess("Demand added.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add demand.");
    }
  };

  const handleRun = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventId) return;
    setError(null);
    setSuccess(null);
    try {
      const run = await api.runOptimisation(eventId, {
        scenario_name: scenarioName,
        currency: "INR",
        budget: budget ? Number(budget) : null,
        algorithm,
        constraints: { allow_unmet_demand: allowUnmet },
      });
      setSelectedRunId(run.id);
      setSuccess(`${run.scenario_name}: ${run.solver_status} (${run.cost_total} ${run.currency})`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Optimisation failed.");
    }
  };

  const handleSavePlan = async (runId: string) => {
    setError(null);
    try {
      const saved = await api.savePlan(runId, { reserve_inventory: false });
      setSuccess(`Saved plan "${saved.scenario_name}".`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed.");
    }
  };

  const activeRun = runs.find((r) => r.id === selectedRunId) ?? runs[0] ?? null;
  const compareRun = runs.find((r) => r.id === compareRunId) ?? null;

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

      {hasRole("coordinator") && (
        <section className="card">
          <h3>Run Cost Optimisation</h3>
          <form onSubmit={(e) => void handleRun(e)}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="opt-name">Scenario</label>
                <input id="opt-name" required value={scenarioName} onChange={(e) => setScenarioName(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="opt-budget">Budget (INR)</label>
                <input id="opt-budget" type="number" min={0} value={budget} onChange={(e) => setBudget(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="opt-algo">Solver</label>
                <select id="opt-algo" value={algorithm} onChange={(e) => setAlgorithm(e.target.value)}>
                  <option value="ortools_min_cost">OR-Tools CBC</option>
                  <option value="greedy_baseline">Greedy Baseline</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="opt-unmet">Unmet Demand</label>
                <select id="opt-unmet" value={allowUnmet ? "yes" : "no"} onChange={(e) => setAllowUnmet(e.target.value === "yes")}>
                  <option value="yes">Allow partial</option>
                  <option value="no">Require 100%</option>
                </select>
              </div>
            </div>
            <button type="submit" className="btn">
              Run Solver
            </button>
          </form>
        </section>
      )}

      {runs.length > 0 && activeRun && (
        <section className="card">
          <div className="toolbar">
            <div className="btn-group">
              <span className={badgeClassForValue(activeRun.solver_status)}>{activeRun.solver_status}</span>
              <DataModeBadge mode={activeRun.data_mode} />
              {activeRun.is_saved_plan && <span className="badge badge-ok">SAVED</span>}
              <strong>
                {activeRun.cost_total} {activeRun.currency}
              </strong>
              <span className="muted">
                (Supply {activeRun.supply_cost_total} + Transport {activeRun.transport_cost_total})
              </span>
            </div>
            <div className="btn-group">
              <select aria-label="Select run" value={activeRun.id} onChange={(e) => setSelectedRunId(e.target.value)}>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.scenario_name} ({r.cost_total} {r.currency})
                  </option>
                ))}
              </select>
              <select aria-label="Compare run" value={compareRunId ?? ""} onChange={(e) => setCompareRunId(e.target.value || null)}>
                <option value="">Compare...</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.scenario_name}
                  </option>
                ))}
              </select>
              {hasRole("coordinator") && !activeRun.is_saved_plan && activeRun.solver_status !== "infeasible" && (
                <button type="button" className="btn btn-sm" onClick={() => void handleSavePlan(activeRun.id)}>
                  Save Plan
                </button>
              )}
            </div>
          </div>

          {compareRun && (
            <div className="alert-box alert-warn">
              Delta vs {compareRun.scenario_name}: {(activeRun.cost_total - compareRun.cost_total).toFixed(2)} {activeRun.currency}
            </div>
          )}

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Depot</th>
                  <th scope="col">Sector</th>
                  <th scope="col">Resource</th>
                  <th scope="col">Allocated</th>
                  <th scope="col">Unmet</th>
                  <th scope="col">Cost</th>
                </tr>
              </thead>
              <tbody>
                {activeRun.allocations.map((a) => (
                  <tr key={a.id}>
                    <td>{a.depot_name}</td>
                    <td>{a.area_name}</td>
                    <td>{a.resource_name}</td>
                    <td>
                      {a.quantity} {a.unit}
                    </td>
                    <td>{a.unmet_quantity > 0 ? <span className="badge badge-err">{a.unmet_quantity}</span> : 0}</td>
                    <td>
                      {(a.supply_cost + a.transport_cost).toFixed(2)} {activeRun.currency}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <div className="grid-2">
        <section className="card">
          <h3>Depot Stock ({inventory.length})</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Depot</th>
                  <th scope="col">Resource</th>
                  <th scope="col">Avail</th>
                  <th scope="col">Unit Cost</th>
                </tr>
              </thead>
              <tbody>
                {inventory.map((i) => (
                  <tr key={i.id}>
                    <td>{i.depot_name}</td>
                    <td>{i.resource_name}</td>
                    <td>
                      {i.available_quantity}/{i.quantity}
                    </td>
                    <td>
                      {i.unit_cost} {i.currency}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card">
          <div className="toolbar">
            <h3>Demands ({demands.length})</h3>
            {hasRole("coordinator") && areas.length > 0 && resources.length > 0 && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowDemandForm((v) => !v)}>
                {showDemandForm ? "Close" : "+ Demand"}
              </button>
            )}
          </div>
          {showDemandForm && (
            <form onSubmit={(e) => void handleAddDemand(e)} style={{ marginBottom: "0.75rem" }}>
              <div className="form-grid">
                <div className="field">
                  <label htmlFor="dem-area">Sector</label>
                  <select id="dem-area" value={demandAreaId} onChange={(e) => setDemandAreaId(e.target.value)}>
                    {areas.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="dem-res">Resource</label>
                  <select id="dem-res" value={demandResourceId} onChange={(e) => setDemandResourceId(e.target.value)}>
                    {resources.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="dem-qty">Qty</label>
                  <input id="dem-qty" type="number" min={0} value={demandQty} onChange={(e) => setDemandQty(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="dem-wt">Weight</label>
                  <input id="dem-wt" type="number" min={0.1} step="0.1" value={demandWeight} onChange={(e) => setDemandWeight(e.target.value)} />
                </div>
              </div>
              <button type="submit" className="btn btn-sm">
                Add
              </button>
            </form>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Sector</th>
                  <th scope="col">Resource</th>
                  <th scope="col">Qty</th>
                </tr>
              </thead>
              <tbody>
                {demands.map((d) => (
                  <tr key={d.id}>
                    <td>{d.area_name}</td>
                    <td>{d.resource_name}</td>
                    <td>{d.requested_quantity}</td>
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
