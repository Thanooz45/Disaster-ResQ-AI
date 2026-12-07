import { NavLink } from "react-router-dom";
import { EventRecord } from "../api/client";
import { DataModeBadge, FreshnessBadge, badgeClassForValue } from "./ProvenanceBadge";

const FLOW_STAGES = [
  { suffix: "", label: "1. Map" },
  { suffix: "/evidence", label: "2. Evidence" },
  { suffix: "/analysis", label: "3. Review" },
  { suffix: "/priorities", label: "4. Priority" },
  { suffix: "/planning", label: "5. Cost Plan" },
  { suffix: "/coordination", label: "6. Teams & Routes" },
  { suffix: "/alerts", label: "7. Alerts" },
];

export function EventSubnav({ event }: { event: EventRecord | null }) {
  if (!event) return null;
  const base = `/events/${event.id}`;
  return (
    <div>
      <div className="toolbar" style={{ marginBottom: "0.6rem" }}>
        <div className="btn-group">
          <h2 style={{ margin: 0, fontSize: "1.1rem" }}>{event.name}</h2>
          <span className={badgeClassForValue(event.status)}>{event.status}</span>
          <DataModeBadge mode={event.data_mode} />
          <FreshnessBadge freshness={event.freshness} />
        </div>
        <span className="muted">
          {event.source_name} · {new Date(event.started_at).toLocaleDateString()}
        </span>
      </div>

      <nav className="flow-stepper" aria-label="End-to-end disaster workflow flow">
        {FLOW_STAGES.map((stage, idx) => (
          <span key={stage.label} style={{ display: "inline-flex", alignItems: "center", gap: "0.3rem" }}>
            <NavLink to={`${base}${stage.suffix}`} end={stage.suffix === ""} className="flow-step">
              {stage.label}
            </NavLink>
            {idx < FLOW_STAGES.length - 1 && (
              <span className="flow-arrow" aria-hidden="true">
                →
              </span>
            )}
          </span>
        ))}
      </nav>
    </div>
  );
}
