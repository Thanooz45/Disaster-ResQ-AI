import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  AffectedAreaRecord,
  api,
  DamageObservationRecord,
  EventRecord,
  ObservationRecord,
  ReferenceLayerRecord,
  RiskRecord,
  RouteRecord,
  TeamRecord,
} from "../api/client";
import { AssistantPanel } from "../components/AssistantPanel";
import { EventMap } from "../components/EventMap";
import { EventSubnav } from "../components/EventSubnav";

export function EventWorkspacePage() {
  const { eventId } = useParams<{ eventId: string }>();
  const [event, setEvent] = useState<EventRecord | null>(null);
  const [areas, setAreas] = useState<AffectedAreaRecord[]>([]);
  const [layers, setLayers] = useState<ReferenceLayerRecord[]>([]);
  const [risks, setRisks] = useState<RiskRecord[]>([]);
  const [teams, setTeams] = useState<TeamRecord[]>([]);
  const [routes, setRoutes] = useState<RouteRecord[]>([]);
  const [observations, setObservations] = useState<ObservationRecord[]>([]);
  const [damageObservations, setDamageObservations] = useState<DamageObservationRecord[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!eventId) return;
    setError(null);
    try {
      const [ev, ar, lay, rk, tm, rt, obs, damage] = await Promise.all([
        api.getEvent(eventId),
        api.listAffectedAreas(eventId),
        api.listReferenceLayers(eventId),
        api.listRisk(eventId),
        api.listTeams(),
        api.listRoutes(eventId),
        api.listObservations(eventId),
        api.listDamageObservations(eventId),
      ]);
      setEvent(ev);
      setAreas(ar.items);
      setLayers(lay.items);
      setRisks(rk.items);
      setTeams(tm.items);
      setRoutes(rt.items);
      setObservations(obs.items);
      setDamageObservations(damage.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load event.");
    }
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) {
    return (
      <div role="alert" className="alert-box alert-err">
        {error}
      </div>
    );
  }
  if (!event) {
    return <p className="muted">Loading...</p>;
  }

  return (
    <div>
      <EventSubnav event={event} />

      <EventMap
        event={event}
        areas={areas}
        referenceLayers={layers}
        risks={risks}
        teams={teams}
        routes={routes}
        observations={observations}
        damageObservations={damageObservations}
      />

      <AssistantPanel eventId={event.id} />

      {event.limitations.length > 0 && (
        <details className="card">
          <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: "0.86rem" }}>
            Provenance &amp; Limitations ({event.limitations.length})
          </summary>
          <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.2rem" }}>
            {event.limitations.map((lim, i) => (
              <li key={i} className="muted">
                {lim}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
