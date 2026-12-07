"""Phase 2 team-to-task assignment proposal engine (human-approved coordination only)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from app.core.provenance import compute_freshness
from app.services.geospatial import geometry_centroid_lonlat, haversine_distance_m


def propose_team_assignments(
    *,
    tasks: List[Any],
    teams: List[Any],
    latest_location_by_team: Dict[str, Any],
    area_by_id: Dict[str, Any],
    stale_threshold_minutes: int = 120,
    allowed_team_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Propose team-to-task matches constrained by status, freshness, capability, and capacity.

    Every excluded team includes an explicit reason; uncovered tasks are reported.
    This creates proposals only — never autonomous dispatch.
    """
    proposals: List[Dict[str, Any]] = []
    uncovered_tasks: List[Dict[str, Any]] = []
    used_team_ids = set()

    ordered_tasks = sorted(tasks, key=lambda t: (t.priority, t.requested_at))
    candidate_pool = (
        [t for t in teams if t.id in set(allowed_team_ids)] if allowed_team_ids else list(teams)
    )

    for task in ordered_tasks:
        area = area_by_id.get(task.area_id)
        area_lonlat = geometry_centroid_lonlat(area.geometry) if area else (0.0, 0.0)
        exclusions: List[Dict[str, str]] = []
        eligible: List[Tuple[float, Any]] = []

        for team in candidate_pool:
            if team.id in used_team_ids:
                exclusions.append({"team_id": team.id, "callsign": team.callsign, "reason": "Already proposed for a higher-priority task."})
                continue
            if team.status != "available":
                exclusions.append({"team_id": team.id, "callsign": team.callsign, "reason": f"Team status is '{team.status}' (not available)."})
                continue
            loc = latest_location_by_team.get(team.id)
            loc_freshness = compute_freshness(loc.observed_at, stale_threshold_minutes) if loc else "unknown"
            if loc_freshness != "current":
                exclusions.append({"team_id": team.id, "callsign": team.callsign, "reason": f"Team location freshness is '{loc_freshness}'; requires current check-in."})
                continue
            if task.required_capability not in (team.capabilities or []):
                exclusions.append({"team_id": team.id, "callsign": team.callsign, "reason": f"Missing required capability '{task.required_capability}'."})
                continue
            if team.capacity < task.required_people:
                exclusions.append({"team_id": team.id, "callsign": team.callsign, "reason": f"Team capacity ({team.capacity}) below required people ({task.required_people})."})
                continue

            t_geom = loc.geometry if loc else team.base_geometry
            t_lon, t_lat = geometry_centroid_lonlat(t_geom)
            dist_m = haversine_distance_m(t_lon, t_lat, area_lonlat[0], area_lonlat[1])
            eligible.append((dist_m, team))

        if not eligible:
            uncovered_tasks.append(
                {
                    "task_id": task.id,
                    "title": task.title,
                    "required_capability": task.required_capability,
                    "exclusions": exclusions,
                }
            )
            continue

        eligible.sort(key=lambda pair: (pair[0], pair[1].callsign))
        dist_m, chosen_team = eligible[0]
        used_team_ids.add(chosen_team.id)
        proposals.append(
            {
                "task_id": task.id,
                "team_id": chosen_team.id,
                "rationale": (
                    f"Matched {chosen_team.callsign} (capacity {chosen_team.capacity}, current location, "
                    f"~{round(dist_m / 1000.0, 2)} km from sector) for '{task.title}'. Human approval required."
                ),
                "exclusions_summary": exclusions,
            }
        )

    return {"proposals": proposals, "uncovered_tasks": uncovered_tasks}
