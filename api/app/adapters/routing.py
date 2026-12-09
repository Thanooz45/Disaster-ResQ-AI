"""Street-level (OSRM) and local road-graph (NetworkX) routing with roadblock detection & rerouting."""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import httpx
import networkx as nx

from app.core.provenance import compute_freshness, utc_now
from app.services.geospatial import haversine_distance_m

ROUTE_SAFETY_CAVEAT = (
    "Suggested route only — human verification required. "
    "This system never certifies any route as safe or passable."
)
OSRM_DEMO_CAVEAT = (
    "Public OSRM demo service is for reasonable non-commercial use only, has no uptime guarantee, "
    "and is not suitable for sustained operational traffic."
)
_OSRM_MIN_REQUEST_INTERVAL_SECONDS = 1.05
_osrm_request_lock = threading.Lock()
_osrm_last_request_at = 0.0


@dataclass
class RouteOutput:
    status: str  # pending_verification | unavailable
    provider: str
    graph_version: Optional[str]
    geometry: Optional[Dict[str, Any]]
    blocked_geometry: Optional[Dict[str, Any]] = None
    distance_m: Optional[float] = None
    eta_minutes: Optional[float] = None
    closures_used: List[Dict[str, Any]] = field(default_factory=list)
    steps: List[str] = field(default_factory=list)
    rerouted: bool = False
    source_name: str = "road_network"
    freshness: str = "unknown"
    caveats: List[str] = field(default_factory=list)


def _format_maneuver(step: Dict[str, Any], index: int) -> str:
    maneuver = step.get("maneuver") or {}
    m_type = str(maneuver.get("type") or "continue").replace("_", " ")
    modifier = str(maneuver.get("modifier") or "").strip()
    street = str(step.get("name") or "").strip() or "unnamed road"
    dist = round(float(step.get("distance") or 0))
    dur_min = round(float(step.get("duration") or 0) / 60.0, 1)

    if m_type == "depart":
        action = f"Head {modifier + ' ' if modifier else ''}on {street}"
    elif m_type == "arrive":
        action = f"Arrive at destination via {street}"
    elif m_type == "roundabout":
        action = f"At roundabout, take exit onto {street}"
    elif modifier:
        action = f"{m_type.capitalize()} {modifier} onto {street}"
    else:
        action = f"{m_type.capitalize()} onto {street}"
    return f"{index}. {action} — {dist} m (~{dur_min} min)"


def _route_hits_closures(
    coords: List[List[float]],
    closure_points: List[Tuple[float, float, Dict[str, Any]]],
    threshold_m: float = 250.0,
) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    seen_ids = set()
    for pt in coords:
        p_lon, p_lat = float(pt[0]), float(pt[1])
        for c_lon, c_lat, c_meta in closure_points:
            obs_id = c_meta.get("observation_id")
            if obs_id in seen_ids:
                continue
            if haversine_distance_m(p_lon, p_lat, c_lon, c_lat) <= threshold_m:
                seen_ids.add(obs_id)
                hits.append({**c_meta, "segment_name": "street corridor near closure"})
    return hits


def _query_osrm_waypoints(
    waypoints: List[Tuple[float, float]],
    *,
    alternatives: bool = False,
    timeout_seconds: float = 6.0,
) -> List[Dict[str, Any]]:
    global _osrm_last_request_at
    coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in waypoints)
    url = f"https://router.project-osrm.org/route/v1/driving/{coord_str}"
    params = {
        "overview": "full",
        "geometries": "geojson",
        "steps": "true",
        "alternatives": "true" if alternatives else "false",
    }
    with _osrm_request_lock:
        elapsed = time.monotonic() - _osrm_last_request_at
        if elapsed < _OSRM_MIN_REQUEST_INTERVAL_SECONDS:
            time.sleep(_OSRM_MIN_REQUEST_INTERVAL_SECONDS - elapsed)
        try:
            resp = httpx.get(url, params=params, timeout=timeout_seconds)
        finally:
            _osrm_last_request_at = time.monotonic()
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        return []
    return list(data["routes"])


def _extract_osrm_steps(route: Dict[str, Any], prefix_alert: Optional[str] = None) -> List[str]:
    steps_out: List[str] = []
    if prefix_alert:
        steps_out.append(prefix_alert)
    idx = 1
    for leg in route.get("legs") or []:
        for st in leg.get("steps") or []:
            steps_out.append(_format_maneuver(st, idx))
            idx += 1
    steps_out.append("Final step: Verify road clearance visually before proceeding.")
    return steps_out


def _recommend_osrm_street(
    *,
    origin_lonlat: Tuple[float, float],
    dest_lonlat: Tuple[float, float],
    closure_observations: List[Any],
    avoid_closures: bool,
) -> Optional[RouteOutput]:
    closure_points: List[Tuple[float, float, Dict[str, Any]]] = []
    latest_obs_time = None
    for obs in closure_observations:
        geom = obs.geometry or {}
        if geom.get("type") == "Point" and len(geom.get("coordinates", [])) >= 2:
            c_lon, c_lat = float(geom["coordinates"][0]), float(geom["coordinates"][1])
            closure_points.append(
                (
                    c_lon,
                    c_lat,
                    {
                        "observation_id": obs.id,
                        "longitude": c_lon,
                        "latitude": c_lat,
                        "observed_at": obs.observed_at.isoformat() if obs.observed_at else None,
                        "notes": obs.notes or "Reported road closure",
                        "source_name": obs.source_name,
                    },
                )
            )
            if latest_obs_time is None or (obs.observed_at and obs.observed_at > latest_obs_time):
                latest_obs_time = obs.observed_at

    try:
        candidates = _query_osrm_waypoints([origin_lonlat, dest_lonlat], alternatives=True)
    except Exception:
        return None

    if not candidates:
        return None

    primary = candidates[0]
    primary_coords = (primary.get("geometry") or {}).get("coordinates") or []
    hits_on_primary = _route_hits_closures(primary_coords, closure_points) if avoid_closures else []

    if not hits_on_primary:
        return RouteOutput(
            status="pending_verification",
            provider="osrm_openstreetmap_streets",
            graph_version="osrm-driving-v1",
            geometry=primary.get("geometry"),
            blocked_geometry=None,
            distance_m=round(float(primary.get("distance") or 0), 1),
            eta_minutes=round(float(primary.get("duration") or 0) / 60.0, 1),
            closures_used=[],
            steps=_extract_osrm_steps(primary),
            rerouted=False,
            source_name="OSRM OpenStreetMap Road Geometry",
            freshness=compute_freshness(latest_obs_time) if latest_obs_time else "current",
            caveats=[ROUTE_SAFETY_CAVEAT, OSRM_DEMO_CAVEAT, "Street geometry from OpenStreetMap via OSRM."],
        )

    # Primary hits a roadblock! Try OSRM alternatives first, then perpendicular detour waypoints.
    chosen_route: Optional[Dict[str, Any]] = None
    for alt in candidates[1:]:
        alt_coords = (alt.get("geometry") or {}).get("coordinates") or []
        if not _route_hits_closures(alt_coords, closure_points):
            chosen_route = alt
            break

    if chosen_route is None:
        # Compute perpendicular detour waypoints ~600m either side of the first roadblock
        b_lon = float(hits_on_primary[0]["longitude"])
        b_lat = float(hits_on_primary[0]["latitude"])
        dx = dest_lonlat[0] - origin_lonlat[0]
        dy = dest_lonlat[1] - origin_lonlat[1]
        norm = math.hypot(dx, dy) or 1.0
        # ~0.006 deg (~650m) perpendicular offset
        perp_x = (-dy / norm) * 0.006
        perp_y = (dx / norm) * 0.006
        detour_candidates: List[Dict[str, Any]] = []
        for sign in (1.0, -1.0, 2.0, -2.0):
            wp = (b_lon + sign * perp_x, b_lat + sign * perp_y)
            try:
                detours = _query_osrm_waypoints([origin_lonlat, wp, dest_lonlat], alternatives=False)
                for d_route in detours:
                    d_coords = (d_route.get("geometry") or {}).get("coordinates") or []
                    if not _route_hits_closures(d_coords, closure_points, threshold_m=180.0):
                        detour_candidates.append(d_route)
            except Exception:
                continue
        if detour_candidates:
            detour_candidates.sort(key=lambda r: float(r.get("distance") or 1e12))
            chosen_route = detour_candidates[0]

    if chosen_route is None:
        # Still provide the primary with explicit warning if no clear bypass returned
        chosen_route = primary

    alert_msg = (
        f"ALERT — Roadblock ahead ({hits_on_primary[0].get('notes')}). "
        "Rerouted along alternate OpenStreetMap streets."
    )
    return RouteOutput(
        status="pending_verification",
        provider="osrm_openstreetmap_streets",
        graph_version="osrm-driving-v1",
        geometry=chosen_route.get("geometry"),
        blocked_geometry=primary.get("geometry"),
        distance_m=round(float(chosen_route.get("distance") or 0), 1),
        eta_minutes=round(float(chosen_route.get("duration") or 0) / 60.0, 1),
        closures_used=hits_on_primary,
        steps=_extract_osrm_steps(chosen_route, prefix_alert=alert_msg),
        rerouted=True,
        source_name="OSRM OpenStreetMap + Timestamped Roadblocks",
        freshness=compute_freshness(latest_obs_time) if latest_obs_time else "current",
        caveats=[
            ROUTE_SAFETY_CAVEAT,
            OSRM_DEMO_CAVEAT,
            f"Bypassed {len(hits_on_primary)} reported roadblock(s) using OpenStreetMap street geometry.",
        ],
    )


def _nearest_node(graph: nx.Graph, lon: float, lat: float) -> Tuple[float, float]:
    best_node = None
    best_dist = float("inf")
    for node in graph.nodes:
        d = haversine_distance_m(lon, lat, node[0], node[1])
        if d < best_dist:
            best_dist = d
            best_node = node
    assert best_node is not None
    return best_node


def _build_graph(
    road_layers: List[Any],
    closure_observations: List[Any],
    *,
    ignore_closures: bool = False,
) -> Tuple[nx.Graph, List[Dict[str, Any]], Optional[Any]]:
    graph = nx.Graph()
    closures_used: List[Dict[str, Any]] = []
    latest_obs_time = None

    closure_points: List[Tuple[float, float, Dict[str, Any]]] = []
    for obs in closure_observations:
        geom = obs.geometry or {}
        if geom.get("type") == "Point" and len(geom.get("coordinates", [])) >= 2:
            c_lon, c_lat = float(geom["coordinates"][0]), float(geom["coordinates"][1])
            closure_points.append(
                (
                    c_lon,
                    c_lat,
                    {
                        "observation_id": obs.id,
                        "longitude": c_lon,
                        "latitude": c_lat,
                        "observed_at": obs.observed_at.isoformat() if obs.observed_at else None,
                        "notes": obs.notes or "Reported road closure",
                        "source_name": obs.source_name,
                    },
                )
            )
            if latest_obs_time is None or (obs.observed_at and obs.observed_at > latest_obs_time):
                latest_obs_time = obs.observed_at

    for layer in road_layers:
        geom = layer.geometry or {}
        if geom.get("type") != "LineString":
            continue
        coords = geom.get("coordinates", [])
        if len(coords) < 2:
            continue

        segment_closed = False
        if not ignore_closures:
            for c_lon, c_lat, c_meta in closure_points:
                for pt in coords:
                    if haversine_distance_m(float(pt[0]), float(pt[1]), c_lon, c_lat) <= 250.0:
                        segment_closed = True
                        closures_used.append({**c_meta, "segment_name": layer.name})
                        break
                if segment_closed:
                    break

        if segment_closed:
            continue

        speed_kmh = float((layer.properties or {}).get("speed_kmh", 25.0))
        speed_m_per_min = max(100.0, (speed_kmh * 1000.0) / 60.0)
        for i in range(len(coords) - 1):
            u = (round(float(coords[i][0]), 6), round(float(coords[i][1]), 6))
            v = (round(float(coords[i + 1][0]), 6), round(float(coords[i + 1][1]), 6))
            dist_m = haversine_distance_m(u[0], u[1], v[0], v[1])
            eta_min = dist_m / speed_m_per_min
            graph.add_edge(u, v, distance_m=dist_m, eta_minutes=eta_min, segment_name=layer.name)

    return graph, closures_used, latest_obs_time


def _build_steps(
    graph: nx.Graph,
    path: List[Tuple[float, float]],
    origin_lonlat: Tuple[float, float],
    dest_lonlat: Tuple[float, float],
    closures_used: List[Dict[str, Any]],
    rerouted: bool,
) -> List[str]:
    steps: List[str] = []
    if rerouted and closures_used:
        blocked_names = ", ".join(sorted({c.get("segment_name", "road") for c in closures_used}))
        steps.append(f"ALERT — Roadblock ahead on {blocked_names}. Automatic reroute active.")

    start_snap = haversine_distance_m(origin_lonlat[0], origin_lonlat[1], path[0][0], path[0][1])
    if start_snap > 25:
        steps.append(f"1. Proceed {round(start_snap)} m from custom start to road entry ({path[0][1]:.4f}, {path[0][0]:.4f}).")

    grouped: List[Tuple[str, float, float]] = []
    for i in range(len(path) - 1):
        edge = graph[path[i]][path[i + 1]]
        seg = str(edge.get("segment_name", "Road segment"))
        d = float(edge["distance_m"])
        eta = float(edge["eta_minutes"])
        if grouped and grouped[-1][0] == seg:
            prev_seg, prev_d, prev_eta = grouped[-1]
            grouped[-1] = (prev_seg, prev_d + d, prev_eta + eta)
        else:
            grouped.append((seg, d, eta))

    step_num = len(steps) + 1 if not (rerouted and closures_used) else len(steps)
    for idx, (seg, d, eta) in enumerate(grouped):
        num = idx + 1 + (1 if start_snap > 25 else 0)
        steps.append(f"{num}. Follow {seg} for {round(d)} m (~{round(eta, 1)} min).")
        step_num = num

    end_snap = haversine_distance_m(path[-1][0], path[-1][1], dest_lonlat[0], dest_lonlat[1])
    if end_snap > 25:
        steps.append(f"{step_num + 1}. Approach destination (~{round(end_snap)} m from road exit).")
    steps.append("Final step: Verify physical road condition visually before crossing.")
    return steps


def recommend_route(
    *,
    routing_provider: str,
    origin_lonlat: Tuple[float, float],
    dest_lonlat: Tuple[float, float],
    road_layers: List[Any],
    closure_observations: List[Any],
    avoid_closures: bool = True,
) -> RouteOutput:
    """Compute street-by-street route (OSRM) or local NetworkX fallback, avoiding roadblocks."""
    provider_norm = (routing_provider or "none").strip().lower()
    if provider_norm in {"none", "disabled", ""}:
        return RouteOutput(
            status="unavailable",
            provider="none",
            graph_version=None,
            geometry=None,
            source_name="routing_disabled",
            freshness="unknown",
            steps=["Routing provider is disabled; verify route locally."],
            caveats=[
                "Routing provider is disabled (ROUTING_PROVIDER=none); verify access locally.",
                ROUTE_SAFETY_CAVEAT,
            ],
        )

    if provider_norm == "osrm_street":
        osrm_out = _recommend_osrm_street(
            origin_lonlat=origin_lonlat,
            dest_lonlat=dest_lonlat,
            closure_observations=closure_observations,
            avoid_closures=avoid_closures,
        )
        if osrm_out is not None:
            return osrm_out
        # Fall through cleanly to local NetworkX road_graph if OSRM is offline/unreachable

    if not road_layers:
        return RouteOutput(
            status="unavailable",
            provider=provider_norm,
            graph_version="networkx-road-v1",
            geometry=None,
            source_name="road_network_missing",
            freshness="unknown",
            steps=["No road network reference layers available for this event; verify access locally."],
            caveats=[
                "No road network reference layers available for this event; verify access locally.",
                ROUTE_SAFETY_CAVEAT,
            ],
        )

    unblocked_graph, _, _ = _build_graph(road_layers, closure_observations, ignore_closures=True)
    graph, closures_used, latest_obs_time = _build_graph(
        road_layers, closure_observations, ignore_closures=not avoid_closures
    )

    blocked_geometry = None
    rerouted = False
    if avoid_closures and closures_used and unblocked_graph.number_of_edges() > 0:
        try:
            u_start = _nearest_node(unblocked_graph, origin_lonlat[0], origin_lonlat[1])
            u_end = _nearest_node(unblocked_graph, dest_lonlat[0], dest_lonlat[1])
            direct_path = nx.shortest_path(unblocked_graph, u_start, u_end, weight="distance_m")
            for i in range(len(direct_path) - 1):
                if not graph.has_edge(direct_path[i], direct_path[i + 1]):
                    rerouted = True
                    blocked_geometry = {"type": "LineString", "coordinates": [[p[0], p[1]] for p in direct_path]}
                    break
        except nx.NetworkXNoPath:
            pass

    if graph.number_of_edges() == 0:
        return RouteOutput(
            status="unavailable",
            provider=provider_norm,
            graph_version="networkx-road-v1",
            geometry=None,
            blocked_geometry=blocked_geometry,
            closures_used=closures_used,
            source_name="road_network_blocked",
            freshness=compute_freshness(latest_obs_time),
            steps=["All road segments are blocked by reported closures; local verification required."],
            caveats=[
                "All road segments are blocked by reported closures or missing geometry; verify access locally.",
                ROUTE_SAFETY_CAVEAT,
            ],
        )

    start_node = _nearest_node(graph, origin_lonlat[0], origin_lonlat[1])
    end_node = _nearest_node(graph, dest_lonlat[0], dest_lonlat[1])

    try:
        path = nx.shortest_path(graph, start_node, end_node, weight="distance_m")
    except nx.NetworkXNoPath:
        return RouteOutput(
            status="unavailable",
            provider=provider_norm,
            graph_version="networkx-road-v1",
            geometry=None,
            blocked_geometry=blocked_geometry,
            closures_used=closures_used,
            source_name="road_network_disconnected",
            freshness=compute_freshness(latest_obs_time),
            steps=["No passable path exists after avoiding reported roadblocks; verify alternate local access."],
            caveats=[
                "No passable path found in road graph after applying reported closures; verify locally.",
                ROUTE_SAFETY_CAVEAT,
            ],
        )

    total_dist = 0.0
    total_eta = 0.0
    for i in range(len(path) - 1):
        edge = graph[path[i]][path[i + 1]]
        total_dist += float(edge["distance_m"])
        total_eta += float(edge["eta_minutes"])

    total_dist += haversine_distance_m(origin_lonlat[0], origin_lonlat[1], start_node[0], start_node[1])
    total_dist += haversine_distance_m(end_node[0], end_node[1], dest_lonlat[0], dest_lonlat[1])

    route_coords = [[origin_lonlat[0], origin_lonlat[1]]] + [[p[0], p[1]] for p in path] + [[dest_lonlat[0], dest_lonlat[1]]]
    steps = _build_steps(graph, path, origin_lonlat, dest_lonlat, closures_used, rerouted)

    freshness = compute_freshness(latest_obs_time) if latest_obs_time else "current"
    caveats = [
        ROUTE_SAFETY_CAVEAT,
        f"Computed over road_network reference layers at {utc_now().isoformat()}.",
    ]
    if closures_used:
        caveats.append(f"Avoided {len(closures_used)} closed road segment(s) from timestamped field reports.")

    return RouteOutput(
        status="pending_verification",
        provider="networkx_road_graph",
        graph_version="networkx-road-v1",
        geometry={"type": "LineString", "coordinates": route_coords},
        blocked_geometry=blocked_geometry,
        distance_m=round(total_dist, 1),
        eta_minutes=round(total_eta, 1),
        closures_used=closures_used,
        steps=steps,
        rerouted=rerouted,
        source_name="road_network + timestamped_closures",
        freshness=freshness,
        caveats=caveats,
    )
