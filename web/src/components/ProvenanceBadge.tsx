export function badgeClassForValue(val: string): string {
  const v = val.toLowerCase();
  if (["ok", "ready", "available", "current", "scored", "accepted", "approved", "verified", "optimal", "feasible", "sent"].includes(v)) {
    return "badge badge-ok";
  }
  if (["demo", "mock_only", "baseline", "proposed", "draft", "pending_verification", "stale", "moderate", "high"].includes(v)) {
    return "badge badge-warn";
  }
  if (["unavailable", "not_ready", "rejected", "infeasible", "declined", "cancelled", "critical", "offline"].includes(v)) {
    return "badge badge-err";
  }
  return "badge badge-neutral";
}

export function DataModeBadge({ mode }: { mode: string }) {
  const label = mode === "demo" ? "DEMO / SYNTHETIC" : mode.toUpperCase();
  return <span className={badgeClassForValue(mode)}>{label}</span>;
}

export function FreshnessBadge({ freshness }: { freshness: string }) {
  return <span className={badgeClassForValue(freshness)}>FRESHNESS: {freshness.toUpperCase()}</span>;
}
