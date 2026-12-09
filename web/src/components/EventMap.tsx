import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  AffectedAreaRecord,
  api,
  CustomRouteResponse,
  DamageObservationRecord,
  DamageCostResponse,
  EventRecord,
  ObservationRecord,
  ReferenceLayerRecord,
  RiskRecord,
  RouteRecord,
  TeamRecord,
  WeatherFeedResponse,
} from "../api/client";
import { DataModeBadge, FreshnessBadge, badgeClassForValue } from "./ProvenanceBadge";

interface EventMapProps {
  event: EventRecord;
  areas: AffectedAreaRecord[];
  referenceLayers: ReferenceLayerRecord[];
  risks: RiskRecord[];
  teams: TeamRecord[];
  routes: RouteRecord[];
  observations?: ObservationRecord[];
  damageObservations?: DamageObservationRecord[];
}

interface BuildingCostHint {
  ownership: string;
  footprintM2: number;
  levels: number;
  grossFloorM2: number;
  matchedTier?: string;
  matchedRebuildInr?: number;
  matchedRebuildDays?: number;
  minorInr: number;
  majorInr: number;
  destroyedInr: number;
  destroyedRebuildDays: number;
}

interface SelectedFeatureInfo {
  kind: string;
  name: string;
  details: string;
  source: string;
  dataMode: string;
  freshness: string;
  buildingCostHint?: BuildingCostHint;
}

interface BuildingPolygon {
  id: string;
  name: string;
  type: string;
  ownership: "public" | "private";
  levels: number;
  footprintM2: number;
  geometry: GeoJSON.Polygon;
}

const SATELLITE_TILE_URL =
  import.meta.env.VITE_MAP_SATELLITE_TILE_URL ||
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";

const LABELS_TILE_URL =
  import.meta.env.VITE_MAP_LABELS_TILE_URL ||
  "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}";

const OSM_TILE_URL =
  import.meta.env.VITE_MAP_OSM_TILE_URL ||
  "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";

const TERRAIN_TILE_URL =
  import.meta.env.VITE_MAP_TERRAIN_TILE_URL ||
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}";
const NASA_GIBS_MODIS_FLOOD_2DAY_URL =
  "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/MODIS_Combined_Flood_2-Day/default/{time}/GoogleMapsCompatible_Level9/{z}/{y}/{x}.png";

const OVERPASS_ENABLED = (import.meta.env.VITE_ENABLE_OSM_OVERPASS ?? "true") !== "false";

const CITY_PRESETS = [
  { label: "Bengaluru", lat: 12.9716, lon: 77.5946 },
  { label: "Chennai", lat: 13.0067, lon: 80.2565 },
  { label: "Mumbai", lat: 19.076, lon: 72.8777 },
];

const PUBLIC_TAGS = new Set([
  "hospital",
  "clinic",
  "school",
  "university",
  "college",
  "civic",
  "public",
  "government",
  "fire_station",
  "police",
  "water_plant",
  "power_substation",
  "shelter",
  "transportation",
]);

function extractPointLatLon(geom: GeoJSON.GeoJsonObject): [number, number] | null {
  if (geom.type === "Point") {
    const coords = (geom as GeoJSON.Point).coordinates;
    if (coords.length >= 2) return [coords[1], coords[0]];
  }
  return null;
}

function estimateRebuildDaysClient(grossFloorM2: number, tier: "minor" | "major" | "destroyed"): number {
  if (tier === "minor") return Math.max(14, Math.round(15 + (grossFloorM2 / 250) * 5));
  if (tier === "major") return Math.max(45, Math.round(60 + (grossFloorM2 / 200) * 15));
  return Math.max(90, Math.round(150 + (grossFloorM2 / 150) * 25));
}

function approxPolygonM2(coords: number[][]): number {
  if (coords.length < 3) return 120;
  let area = 0;
  const meanLat = (coords.reduce((s, p) => s + p[1], 0) / coords.length) * (Math.PI / 180);
  const mLat = 111132.92;
  const mLon = 111412.84 * Math.cos(meanLat);
  for (let i = 0; i < coords.length - 1; i++) {
    const x1 = coords[i][0] * mLon;
    const y1 = coords[i][1] * mLat;
    const x2 = coords[i + 1][0] * mLon;
    const y2 = coords[i + 1][1] * mLat;
    area += x1 * y2 - x2 * y1;
  }
  return Math.max(40, Math.round(Math.abs(area) / 2));
}

export function EventMap({
  event,
  areas,
  referenceLayers,
  risks,
  teams,
  routes,
  observations = [],
  damageObservations = [],
}: EventMapProps) {
  const riskLayerLabel = /flood/i.test(event.hazard_type) ? "Flood Risk" : "Hazard Risk";
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const baseLayerRef = useRef<L.TileLayer | null>(null);
  const labelsLayerRef = useRef<L.TileLayer | null>(null);
  const weatherRadarRef = useRef<L.TileLayer | null>(null);
  const nasaFloodLayerRef = useRef<L.TileLayer | null>(null);

  const [basemap, setBasemap] = useState<"satellite" | "osm" | "terrain">("satellite");
  const [showLabels, setShowLabels] = useState(true);
  const [showBoundary, setShowBoundary] = useState(true);
  const [showAreas, setShowAreas] = useState(true);
  const [showRisk, setShowRisk] = useState(true);
  const [showFacilities, setShowFacilities] = useState(true);
  const [showRoads, setShowRoads] = useState(false);
  const [showTeams, setShowTeams] = useState(true);
  const [showRoutes, setShowRoutes] = useState(true);
  const [showEmergency, setShowEmergency] = useState(true);
  const [showDamage, setShowDamage] = useState(false);
  const [showWeather, setShowWeather] = useState(false);
  const [showNasaFlood, setShowNasaFlood] = useState(false);
  const [nasaFloodDate, setNasaFloodDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [nasaFloodError, setNasaFloodError] = useState(false);
  const [weather, setWeather] = useState<WeatherFeedResponse | null>(null);
  const [weatherLoading, setWeatherLoading] = useState(false);
  const [buildings, setBuildings] = useState<BuildingPolygon[]>([]);
  const [showBuildings, setShowBuildings] = useState(true);
  const [buildingLoading, setBuildingLoading] = useState(false);
  const [buildingError, setBuildingError] = useState<string | null>(null);
  const [selected, setSelected] = useState<SelectedFeatureInfo | null>(null);
  const [viewMode, setViewMode] = useState<"map" | "table">("map");

  // Custom Start -> Destination Directions & Reroute State
  const [showDirectionsPanel, setShowDirectionsPanel] = useState(false);
  const [startLat, setStartLat] = useState("12.985");
  const [startLon, setStartLon] = useState("77.570");
  const [destLat, setDestLat] = useState("12.962");
  const [destLon, setDestLon] = useState("77.585");
  const [pickMode, setPickMode] = useState<"none" | "start" | "dest">("none");
  const [customRoute, setCustomRoute] = useState<CustomRouteResponse | null>(null);
  const [routeError, setRouteError] = useState<string | null>(null);

  // Land & Building Damage Cost State
  const [damageCost, setDamageCost] = useState<DamageCostResponse | null>(null);
  const [damageTierOverride, setDamageTierOverride] = useState<string>("");
  const [costIndex, setCostIndex] = useState("1.0");
  const [costLoading, setCostLoading] = useState(false);
  const [buildingFilter, setBuildingFilter] = useState<"all" | "damaged" | "public" | "private">("all");

  useEffect(() => {
    if (viewMode !== "map" || !containerRef.current) return;
    if (!mapRef.current) {
      const map = L.map(containerRef.current, { center: [12.97, 77.6], zoom: 16, maxZoom: 19 });
      layerGroupRef.current = L.layerGroup().addTo(map);
      mapRef.current = map;
    }

    const map = mapRef.current;
    if (baseLayerRef.current) {
      map.removeLayer(baseLayerRef.current);
      baseLayerRef.current = null;
    }
    if (labelsLayerRef.current) {
      map.removeLayer(labelsLayerRef.current);
      labelsLayerRef.current = null;
    }

    if (basemap === "satellite") {
      baseLayerRef.current = L.tileLayer(SATELLITE_TILE_URL, {
        maxZoom: 19,
        attribution: "Imagery &copy; Esri",
      }).addTo(map);
      if (showLabels) {
        labelsLayerRef.current = L.tileLayer(LABELS_TILE_URL, { maxZoom: 19 }).addTo(map);
      }
    } else if (basemap === "osm") {
      baseLayerRef.current = L.tileLayer(OSM_TILE_URL, {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap",
      }).addTo(map);
    } else {
      baseLayerRef.current = L.tileLayer(TERRAIN_TILE_URL, {
        maxZoom: 19,
        attribution: "Terrain &copy; Esri",
      }).addTo(map);
    }
  }, [viewMode, basemap, showLabels]);

  useEffect(() => {
    const map = mapRef.current;
    if (!showNasaFlood || viewMode !== "map" || !map) {
      if (nasaFloodLayerRef.current && map) {
        map.removeLayer(nasaFloodLayerRef.current);
        nasaFloodLayerRef.current = null;
      }
      return;
    }

    setNasaFloodError(false);
    const paneName = "nasaFloodPane";
    if (!map.getPane(paneName)) {
      map.createPane(paneName).style.zIndex = "350";
    }

    const layer = L.tileLayer(
      NASA_GIBS_MODIS_FLOOD_2DAY_URL.replace("{time}", nasaFloodDate),
      {
        pane: paneName,
        opacity: 0.62,
        maxZoom: 19,
        maxNativeZoom: 9,
        attribution: "NASA LANCE MODIS Flood 2-Day · NASA GIBS",
      }
    );
    const handleTileError = () => setNasaFloodError(true);
    layer.on("tileerror", handleTileError);
    layer.addTo(map);
    nasaFloodLayerRef.current = layer;

    return () => {
      layer.off("tileerror", handleTileError);
      if (map.hasLayer(layer)) map.removeLayer(layer);
      if (nasaFloodLayerRef.current === layer) nasaFloodLayerRef.current = null;
    };
  }, [showNasaFlood, nasaFloodDate, viewMode]);

  useEffect(() => {
    if (!showWeather) {
      if (weatherRadarRef.current && mapRef.current) {
        mapRef.current.removeLayer(weatherRadarRef.current);
        weatherRadarRef.current = null;
      }
      return;
    }
    if (!mapRef.current) return;

    setWeatherLoading(true);
    void api
      .getWeather(event.id)
      .then(setWeather)
      .catch(() =>
        setWeather({
          status: "error",
          provider: "unavailable",
          weather: null,
          error: "Weather summary could not be retrieved.",
        })
      )
      .finally(() => setWeatherLoading(false));

    let cancelled = false;
    void fetch("https://api.rainviewer.com/public/weather-maps.json")
      .then((response) => {
        if (!response.ok) throw new Error(`RainViewer HTTP ${response.status}`);
        return response.json();
      })
      .then((payload: { host?: string; radar?: { past?: Array<{ path: string }>; nowcast?: unknown[] } }) => {
        if (cancelled || !payload.host || !payload.radar?.past?.length) return;
        const latest = payload.radar.past[payload.radar.past.length - 1];
        const map = mapRef.current;
        if (!map) return;
        if (weatherRadarRef.current) {
          map.removeLayer(weatherRadarRef.current);
        }
        weatherRadarRef.current = L.tileLayer(
          `${payload.host}${latest.path}/256/{z}/{x}/{y}/2/1_1.png`,
          {
            maxZoom: 19,
            opacity: 0.72,
            attribution: "Weather radar &copy; RainViewer",
          }
        ).addTo(map);
      })
      .catch(() => {
        // The Open-Meteo summary still remains available without the radar overlay.
      });

    return () => {
      cancelled = true;
      if (weatherRadarRef.current && mapRef.current) {
        mapRef.current.removeLayer(weatherRadarRef.current);
        weatherRadarRef.current = null;
      }
    };
  }, [showWeather, event.id]);

  // Click-on-map handler for picking custom start / destination
  useEffect(() => {
    const map = mapRef.current;
    if (!map || viewMode !== "map") return;
    const onMapClick = (ev: L.LeafletMouseEvent) => {
      if (pickMode === "start") {
        setStartLat(ev.latlng.lat.toFixed(5));
        setStartLon(ev.latlng.lng.toFixed(5));
        setPickMode("none");
      } else if (pickMode === "dest") {
        setDestLat(ev.latlng.lat.toFixed(5));
        setDestLon(ev.latlng.lng.toFixed(5));
        setPickMode("none");
      }
    };
    map.on("click", onMapClick);
    return () => {
      map.off("click", onMapClick);
    };
  }, [pickMode, viewMode]);

  useEffect(() => {
    if (viewMode !== "map" || !mapRef.current || !layerGroupRef.current) return;
    const group = layerGroupRef.current;
    const map = mapRef.current;
    group.clearLayers();

    const boundsCollector = L.featureGroup();

    if (showBoundary && event.area_of_interest) {
      const aoiLayer = L.geoJSON(event.area_of_interest, {
        style: { color: "#38bdf8", weight: 2.5, dashArray: "6 4", fillOpacity: 0.04 },
      }).on("click", () =>
        setSelected({
          kind: "Event AOI",
          name: event.name,
          details: `${event.hazard_type} · ${event.status}`,
          source: event.source_name,
          dataMode: event.data_mode,
          freshness: event.freshness,
        })
      );
      aoiLayer.addTo(group);
      aoiLayer.addTo(boundsCollector);
    }

    if (showBuildings && buildings.length > 0) {
      const costById = new Map((damageCost?.buildings ?? []).map((item) => [item.id, item]));
      for (const b of buildings) {
        const computed = costById.get(b.id);
        const tierColor =
          computed?.damage_tier === "destroyed"
            ? "#dc2626"
            : computed?.damage_tier === "major-damage"
            ? "#ea580c"
            : b.ownership === "public"
            ? "#38bdf8"
            : "#facc15";
        L.geoJSON(b.geometry, {
          style: {
            color: tierColor,
            weight: 1.8,
            fillColor: computed?.damage_tier === "destroyed" ? "#ef4444" : b.ownership === "public" ? "#0284c7" : "#fde047",
            fillOpacity: 0.3,
          },
        })
          .on("click", () => {
            const rate = b.ownership === "public" ? 32000 : 22000;
            const gross = Math.round(b.footprintM2 * b.levels * 10) / 10;
            const full = gross * rate * Number(costIndex || 1);
            const debrisDestroyed = gross * 850 * Number(costIndex || 1);
            setSelected({
              kind: `Real ${b.ownership.toUpperCase()} Building (${b.type})`,
              name: b.name,
              details: `Footprint ${b.footprintM2} m² · ${b.levels} floor(s) · Gross ${gross} m²`,
              source: "OSM Overpass (ODbL)",
              dataMode: "external",
              freshness: "current",
              buildingCostHint: {
                ownership: b.ownership,
                footprintM2: b.footprintM2,
                levels: b.levels,
                grossFloorM2: gross,
                matchedTier: computed?.damage_tier,
                matchedRebuildInr: computed?.rebuild_cost_total,
                matchedRebuildDays: computed?.estimated_rebuild_days,
                minorInr: Math.round(full * 0.15 + debrisDestroyed * 0.15),
                majorInr: Math.round(full * 0.5 + debrisDestroyed * 0.45),
                destroyedInr: Math.round(full + debrisDestroyed),
                destroyedRebuildDays: estimateRebuildDaysClient(gross, "destroyed"),
              },
            });
          })
          .addTo(group);
      }
    }

    if (showAreas) {
      for (const area of areas) {
        const color =
          area.review_status === "accepted" ? "#ef4444" : area.review_status === "rejected" ? "#94a3b8" : "#f59e0b";
        const poly = L.geoJSON(area.geometry, {
          style: {
            color,
            weight: 2,
            dashArray: area.review_status === "proposed" ? "4 4" : undefined,
            fillOpacity: 0.24,
          },
        }).on("click", () =>
          setSelected({
            kind: `Affected (${area.review_status})`,
            name: area.name,
            details: `${(area.area_m2 / 1_000_000).toFixed(2)} km² · ${area.area_class}`,
            source: area.source_name,
            dataMode: area.data_mode,
            freshness: area.freshness,
          })
        );
        poly.addTo(group);
        poly.addTo(boundsCollector);
      }
    }

    if (showRisk) {
      for (const r of risks) {
        L.geoJSON(r.geometry, { style: { color: "#a855f7", weight: 2, dashArray: "2 5", fillOpacity: 0.1 } })
          .on("click", () =>
            setSelected({
              kind: `Risk (${r.category})`,
              name: `Score ${r.score ?? "unknown"}`,
              details: r.model_version,
              source: r.model_version,
              dataMode: r.data_mode,
              freshness: r.freshness,
            })
          )
          .addTo(group);
      }
    }

    if (showDamage) {
      for (const damage of damageObservations) {
        const color =
          damage.review_state === "rejected"
            ? "#64748b"
            : /destroy|severe|major/i.test(damage.severity)
              ? "#b91c1c"
              : /moderate|medium/i.test(damage.severity)
                ? "#ea580c"
                : "#eab308";
        L.geoJSON(damage.geometry, {
          style: { color, weight: 2, fillColor: color, fillOpacity: 0.36 },
          pointToLayer: (_, latlng) =>
            L.circleMarker(latlng, {
              radius: 7,
              color: "#fff",
              weight: 2,
              fillColor: color,
              fillOpacity: 0.95,
            }),
        })
          .on("click", () =>
            setSelected({
              kind: `Damage candidate (${damage.review_state})`,
              name: damage.category,
              details: `${damage.severity}${damage.confidence === null ? "" : ` · confidence ${(damage.confidence * 100).toFixed(0)}%`} · ${damage.model_version}`,
              source: damage.source_name,
              dataMode: damage.data_mode,
              freshness: damage.freshness,
            })
          )
          .addTo(group);
      }
    }

    if (showEmergency && showFacilities) {
      for (const layer of referenceLayers.filter((l) => l.layer_type === "critical_facility")) {
        L.geoJSON(layer.geometry, {
          pointToLayer: (_, latlng) =>
            L.circleMarker(latlng, { radius: 6, color: "#fff", weight: 2, fillColor: "#2563eb", fillOpacity: 0.95 }),
        })
          .on("click", () =>
            setSelected({
              kind: "Public Facility",
              name: layer.name,
              details: String(layer.properties.category ?? "unknown"),
              source: layer.source_name,
              dataMode: layer.data_mode,
              freshness: layer.freshness,
              buildingCostHint: {
                ownership: "public",
                footprintM2: 350,
                levels: 1,
                grossFloorM2: 350,
                minorInr: Math.round(350 * 32000 * 0.15 + 350 * 850 * 0.15),
                majorInr: Math.round(350 * 32000 * 0.5 + 350 * 850 * 0.45),
                destroyedInr: Math.round(350 * 32000 + 350 * 850),
                destroyedRebuildDays: estimateRebuildDaysClient(350, "destroyed"),
              },
            })
          )
          .addTo(group);
      }
    }

    if (showEmergency && showRoads) {
      for (const road of referenceLayers.filter((l) => l.layer_type === "road_network")) {
        L.geoJSON(road.geometry, { style: { color: "#cbd5e1", weight: 3, opacity: 0.85 } })
          .on("click", () =>
            setSelected({
              kind: "Road",
              name: road.name,
              details: `${String(road.properties.speed_kmh ?? "?")} km/h`,
              source: road.source_name,
              dataMode: road.data_mode,
              freshness: road.freshness,
            })
          )
          .addTo(group);
      }
    }

    // Roadblock markers from timestamped road_closure observations
    for (const obs of observations.filter((o) => o.observation_type === "road_closure")) {
      L.geoJSON(obs.geometry, {
        pointToLayer: (_, latlng) =>
          L.circleMarker(latlng, {
            radius: 9,
            color: "#ffffff",
            weight: 2.5,
            fillColor: "#dc2626",
            fillOpacity: 1.0,
          }),
      })
        .on("click", () =>
          setSelected({
            kind: "ROADBLOCK AHEAD",
            name: "Reported Road Closure",
            details: obs.notes ?? "Road closed — reroute required",
            source: obs.source_name,
            dataMode: obs.data_mode,
            freshness: obs.freshness,
          })
        )
        .addTo(group);
    }

    if (showEmergency && showTeams) {
      for (const team of teams) {
        L.geoJSON(team.last_location, {
          pointToLayer: (_, latlng) =>
            L.circleMarker(latlng, {
              radius: 6,
              color: "#fff",
              weight: 2,
              fillColor: team.location_freshness === "current" ? "#16a34a" : "#ca8a04",
              fillOpacity: 0.95,
            }),
        })
          .on("click", () =>
            setSelected({
              kind: `Team (${team.callsign})`,
              name: team.name,
              details: `${team.status} · cap ${team.capacity} · ${team.capabilities.join(", ")}`,
              source: "team_registry",
              dataMode: team.data_mode,
              freshness: team.location_freshness,
            })
          )
          .addTo(group);
      }
    }

    if (showEmergency && showRoutes) {
      for (const route of routes) {
        if (!route.geometry) continue;
        L.geoJSON(route.geometry, { style: { color: "#0ea5e9", weight: 4, dashArray: "8 4" } }).addTo(group);
      }
    }

    // Custom Start -> Destination reroute overlay
    if (customRoute?.blocked_geometry) {
      L.geoJSON(customRoute.blocked_geometry, {
        style: { color: "#dc2626", weight: 4, dashArray: "5 5", opacity: 0.9 },
      }).addTo(group);
    }
    if (customRoute?.geometry) {
      const rLayer = L.geoJSON(customRoute.geometry, {
        style: { color: "#06b6d4", weight: 5, opacity: 0.95 },
      });
      rLayer.addTo(group);
      rLayer.addTo(boundsCollector);

      // Start & Destination markers
      L.circleMarker([Number(startLat), Number(startLon)], {
        radius: 7,
        color: "#fff",
        weight: 2,
        fillColor: "#16a34a",
        fillOpacity: 1,
      }).addTo(group);
      L.circleMarker([Number(destLat), Number(destLon)], {
        radius: 7,
        color: "#fff",
        weight: 2,
        fillColor: "#0284c7",
        fillOpacity: 1,
      }).addTo(group);
    }

    if (boundsCollector.getLayers().length > 0 && !customRoute) {
      map.fitBounds(boundsCollector.getBounds().pad(0.12));
    }
  }, [
    viewMode,
    event,
    areas,
    referenceLayers,
    risks,
    teams,
    routes,
    observations,
    damageObservations,
    buildings,
    damageCost,
    customRoute,
    startLat,
    startLon,
    destLat,
    destLon,
    costIndex,
    showBoundary,
    showBuildings,
    showAreas,
    showRisk,
    showFacilities,
    showRoads,
    showTeams,
    showRoutes,
    showEmergency,
    showDamage,
  ]);

  useEffect(() => {
    return () => {
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
    };
  }, []);

  const fetchOsmBuildings = async () => {
    setBuildingError(null);
    setBuildingLoading(true);
    try {
      const center = mapRef.current?.getCenter();
      const lat = center ? center.lat : 12.9716;
      const lon = center ? center.lng : 77.5946;
      const d = 0.006;
      const query = `[out:json][timeout:15];way["building"](${lat - d},${lon - d},${lat + d},${lon + d});out geom 350;`;

      const res = await fetch("https://overpass-api.de/api/interpreter", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: `data=${encodeURIComponent(query)}`,
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as {
        elements?: Array<{ id: number; tags?: Record<string, string>; geometry?: Array<{ lat: number; lon: number }> }>;
      };
      const parsed: BuildingPolygon[] = [];
      for (const el of data.elements ?? []) {
        if (!el.geometry || el.geometry.length < 3) continue;
        const coords = el.geometry.map((p) => [p.lon, p.lat]);
        if (coords[0][0] !== coords[coords.length - 1][0] || coords[0][1] !== coords[coords.length - 1][1]) {
          coords.push([coords[0][0], coords[0][1]]);
        }
        const bType = (el.tags?.building || "yes").toLowerCase();
        const amenity = (el.tags?.amenity || "").toLowerCase();
        const effectiveType = amenity && PUBLIC_TAGS.has(amenity) ? amenity : bType;
        const ownership: "public" | "private" = PUBLIC_TAGS.has(effectiveType) || el.tags?.operator_type === "government" ? "public" : "private";
        const levels = Math.max(1, Number(el.tags?.["building:levels"]) || 1);
        parsed.push({
          id: String(el.id),
          name: el.tags?.name || `Building #${el.id}`,
          type: effectiveType,
          ownership,
          levels,
          footprintM2: approxPolygonM2(coords),
          geometry: { type: "Polygon", coordinates: [coords] },
        });
      }
      setBuildings(parsed);
      setShowBuildings(true);
      if (parsed.length === 0) {
        setBuildingError("No OSM buildings in view; zoom to an urban block and retry.");
      } else {
        try {
          const costRes = await api.estimateDamageCost(event.id, {
            buildings: parsed.map((b) => ({
              id: b.id,
              name: b.name,
              building_type: b.type,
              ownership: b.ownership,
              levels: b.levels,
              footprint_m2: b.footprintM2,
              geometry: b.geometry,
            })),
            regional_cost_index: Number(costIndex) || 1.0,
            override_damage_tier: damageTierOverride || null,
          });
          setDamageCost(costRes);
        } catch {
          // Optional auto-estimate; user can still click Estimate manually
        }
      }
    } catch (err) {
      setBuildingError(err instanceof Error ? `OSM buildings unavailable (${err.message}).` : "Overpass unavailable.");
    } finally {
      setBuildingLoading(false);
    }
  };

  const handleComputeCustomRoute = async () => {
    setRouteError(null);
    try {
      const res = await api.computeCustomRoute(event.id, {
        origin_lon: Number(startLon),
        origin_lat: Number(startLat),
        dest_lon: Number(destLon),
        dest_lat: Number(destLat),
        avoid_closures: true,
      });
      setCustomRoute(res);
    } catch (err) {
      setRouteError(err instanceof Error ? err.message : "Unable to calculate route.");
    }
  };

  const handleEstimateDamageCost = async () => {
    setCostLoading(true);
    try {
      const res = await api.estimateDamageCost(event.id, {
        buildings: buildings.map((b) => ({
          id: b.id,
          name: b.name,
          building_type: b.type,
          ownership: b.ownership,
          levels: b.levels,
          footprint_m2: b.footprintM2,
          geometry: b.geometry,
        })),
        regional_cost_index: Number(costIndex) || 1.0,
        override_damage_tier: damageTierOverride || null,
      });
      setDamageCost(res);
    } finally {
      setCostLoading(false);
    }
  };

  return (
    <div className="card">
      <div className="toolbar">
        <div className="btn-group">
          <div className="segmented" role="group" aria-label="Basemap switcher">
            <button type="button" className={basemap === "satellite" ? "active" : ""} onClick={() => setBasemap("satellite")}>
              Satellite (Real Buildings)
            </button>
            <button type="button" className={basemap === "osm" ? "active" : ""} onClick={() => setBasemap("osm")}>
              Streets (OSM)
            </button>
            <button type="button" className={basemap === "terrain" ? "active" : ""} onClick={() => setBasemap("terrain")}>
              Terrain
            </button>
          </div>
          {basemap === "satellite" && (
            <button type="button" className={`pill-toggle ${showLabels ? "on" : ""}`} onClick={() => setShowLabels((v) => !v)}>
              Labels
            </button>
          )}
          <span className="muted">
            {basemap === "satellite"
              ? "Esri World Imagery (composite, not live pass)"
              : basemap === "terrain"
                ? "Esri World Topographic"
                : "OpenStreetMap streets"}
          </span>
        </div>

        <div className="btn-group">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setShowDirectionsPanel((v) => !v)}
          >
            {showDirectionsPanel ? "Hide Directions" : "Custom Directions & Reroute"}
          </button>
          <div className="segmented" role="group" aria-label="View mode switch">
            <button type="button" className={viewMode === "map" ? "active" : ""} onClick={() => setViewMode("map")}>
              Map
            </button>
            <button
              type="button"
              className={viewMode === "table" ? "active" : ""}
              onClick={() => {
                if (mapRef.current) {
                  mapRef.current.remove();
                  mapRef.current = null;
                }
                setViewMode("table");
              }}
            >
              Accessible Table View
            </button>
          </div>
        </div>
      </div>

      {showDirectionsPanel && viewMode === "map" && (
        <div style={{ background: "var(--surface-muted)", padding: "0.75rem", borderRadius: "8px", marginBottom: "0.75rem" }}>
          <div className="form-grid" style={{ marginBottom: "0.5rem" }}>
            <div className="field">
              <label htmlFor="st-lat">Start Location (Preset / Pick / Coordinates)</label>
              <div className="btn-group">
                <select
                  aria-label="Quick start location"
                  defaultValue=""
                  onChange={(e) => {
                    if (!e.target.value) return;
                    const [la, lo] = e.target.value.split(",");
                    setStartLat(la);
                    setStartLon(lo);
                  }}
                >
                  <option value="">Quick preset...</option>
                  {teams.map((t) => {
                    const pt = extractPointLatLon(t.last_location);
                    return pt ? (
                      <option key={t.id} value={`${pt[0].toFixed(5)},${pt[1].toFixed(5)}`}>
                        Team {t.callsign} ({t.name})
                      </option>
                    ) : null;
                  })}
                  {referenceLayers
                    .filter((l) => l.layer_type === "critical_facility")
                    .map((f) => {
                      const pt = extractPointLatLon(f.geometry);
                      return pt ? (
                        <option key={f.id} value={`${pt[0].toFixed(5)},${pt[1].toFixed(5)}`}>
                          {f.name}
                        </option>
                      ) : null;
                    })}
                </select>
                <input id="st-lat" value={startLat} onChange={(e) => setStartLat(e.target.value)} style={{ width: "86px" }} />
                <input aria-label="Start Lon" value={startLon} onChange={(e) => setStartLon(e.target.value)} style={{ width: "86px" }} />
                <button
                  type="button"
                  className={`btn btn-sm ${pickMode === "start" ? "" : "btn-secondary"}`}
                  onClick={() => setPickMode(pickMode === "start" ? "none" : "start")}
                >
                  {pickMode === "start" ? "Click Map..." : "Pick"}
                </button>
              </div>
            </div>
            <div className="field">
              <label htmlFor="ds-lat">Destination (Preset / Pick / Coordinates)</label>
              <div className="btn-group">
                <select
                  aria-label="Quick destination location"
                  defaultValue=""
                  onChange={(e) => {
                    if (!e.target.value) return;
                    const [la, lo] = e.target.value.split(",");
                    setDestLat(la);
                    setDestLon(lo);
                  }}
                >
                  <option value="">Quick preset...</option>
                  {referenceLayers
                    .filter((l) => l.layer_type === "critical_facility")
                    .map((f) => {
                      const pt = extractPointLatLon(f.geometry);
                      return pt ? (
                        <option key={f.id} value={`${pt[0].toFixed(5)},${pt[1].toFixed(5)}`}>
                          {f.name}
                        </option>
                      ) : null;
                    })}
                  {teams.map((t) => {
                    const pt = extractPointLatLon(t.last_location);
                    return pt ? (
                      <option key={t.id} value={`${pt[0].toFixed(5)},${pt[1].toFixed(5)}`}>
                        Team {t.callsign}
                      </option>
                    ) : null;
                  })}
                </select>
                <input id="ds-lat" value={destLat} onChange={(e) => setDestLat(e.target.value)} style={{ width: "86px" }} />
                <input aria-label="Dest Lon" value={destLon} onChange={(e) => setDestLon(e.target.value)} style={{ width: "86px" }} />
                <button
                  type="button"
                  className={`btn btn-sm ${pickMode === "dest" ? "" : "btn-secondary"}`}
                  onClick={() => setPickMode(pickMode === "dest" ? "none" : "dest")}
                >
                  {pickMode === "dest" ? "Click Map..." : "Pick"}
                </button>
              </div>
            </div>
            <div className="field" style={{ justifyContent: "flex-end" }}>
              <div className="btn-group">
                <button type="button" className="btn" onClick={() => void handleComputeCustomRoute()}>
                  Get Street Directions &amp; Reroute
                </button>
                {customRoute && (
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setCustomRoute(null)}>
                    Clear
                  </button>
                )}
              </div>
            </div>
          </div>

          {routeError && <div className="alert-box alert-err">{routeError}</div>}

          {customRoute && (
            <div style={{ background: "var(--surface)", padding: "0.75rem", borderRadius: "6px", border: "1px solid var(--border)" }}>
              <div className="btn-group" style={{ marginBottom: "0.45rem" }}>
                <span className={badgeClassForValue(customRoute.status)}>{customRoute.status}</span>
                <span className="badge badge-ok">{customRoute.provider}</span>
                {customRoute.rerouted && <span className="badge badge-err">ROADBLOCK AHEAD · REROUTED ON REAL STREETS</span>}
                {customRoute.distance_m !== null && (
                  <strong>
                    {(customRoute.distance_m / 1000).toFixed(2)} km · ~{customRoute.eta_minutes} min
                  </strong>
                )}
              </div>
              <ol style={{ margin: "0.35rem 0", paddingLeft: "1.25rem", fontSize: "0.84rem", maxHeight: "190px", overflowY: "auto" }}>
                {customRoute.steps.map((s, i) => (
                  <li key={i} style={{ marginBottom: "0.2rem" }}>
                    {s}
                  </li>
                ))}
              </ol>
              <div className="muted" style={{ fontSize: "0.75rem" }}>
                <div>{customRoute.source_name}</div>
                {customRoute.caveats.map((caveat) => (
                  <div key={caveat}>{caveat}</div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {viewMode === "map" ? (
        <>
          <div className="toolbar" style={{ marginBottom: "0.6rem" }}>
            <div className="btn-group" aria-label="Map layer toggles">
              {[
                ["AOI", showBoundary, setShowBoundary],
                [`Affected Areas (${areas.length})`, showAreas, setShowAreas],
                [`${riskLayerLabel} (${risks.length})`, showRisk, setShowRisk],
                [`Damage Assessment (${damageObservations.length})`, showDamage, setShowDamage],
                ["Emergency Planning", showEmergency, setShowEmergency],
                ["Facilities", showFacilities, setShowFacilities],
                ["Roads", showRoads, setShowRoads],
                [`Teams (${teams.length})`, showTeams, setShowTeams],
                [`Routes (${routes.length})`, showRoutes, setShowRoutes],
                ["Weather Radar", showWeather, setShowWeather],
                ["NASA MODIS Flood (2-day)", showNasaFlood, setShowNasaFlood],
              ].map(([label, state, setter]) => (
                <button
                  key={String(label)}
                  type="button"
                  className={`pill-toggle ${state ? "on" : ""}`}
                  onClick={() => (setter as (fn: (v: boolean) => boolean) => void)((v) => !v)}
                >
                  {String(label)}
                </button>
              ))}
              {buildings.length > 0 && (
                <button type="button" className={`pill-toggle ${showBuildings ? "on" : ""}`} onClick={() => setShowBuildings((v) => !v)}>
                  Buildings ({buildings.length})
                </button>
              )}
            </div>

            <div className="btn-group">
              {CITY_PRESETS.map((city) => (
                <button
                  key={city.label}
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => mapRef.current?.setView([city.lat, city.lon], 18)}
                >
                  {city.label}
                </button>
              ))}
              {OVERPASS_ENABLED && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => void fetchOsmBuildings()} disabled={buildingLoading}>
                  {buildingLoading ? "Loading..." : "+ Real Buildings"}
                </button>
              )}
              <button type="button" className="btn btn-sm" onClick={() => void handleEstimateDamageCost()} disabled={costLoading}>
                {costLoading ? "Estimating..." : "Estimate Building/Infra Cost"}
              </button>
            </div>
          </div>

          {showNasaFlood && (
            <section className="nasa-flood-info" aria-label="NASA MODIS two-day flood layer information">
              <div className="nasa-flood-controls">
                <strong>NASA LANCE MODIS Flood (2-Day)</strong>
                <label htmlFor="nasa-flood-date">Observation date (UTC)</label>
                <input
                  id="nasa-flood-date"
                  type="date"
                  value={nasaFloodDate}
                  max={new Date().toISOString().slice(0, 10)}
                  onChange={(e) => setNasaFloodDate(e.target.value)}
                />
              </div>
              <p>
                Source: NASA LANCE / GIBS · Selected UTC date: {nasaFloodDate} · Approximate product
                resolution: 250 m. Near-real-time two-day composite, not a live sensor feed.
              </p>
              <p className="nasa-flood-caveat">
                Optical observations can miss flooding beneath clouds and may include cloud-shadow
                artifacts. Review against local observations and other evidence before use.
              </p>
              {nasaFloodError && (
                <p className="nasa-flood-error" role="status">
                  NASA GIBS tiles are unavailable for this date or currently unreachable. Other map
                  layers remain available.
                </p>
              )}
              <a
                href="https://lance.modaps.eosdis.nasa.gov/flood/"
                target="_blank"
                rel="noreferrer"
              >
                NASA flood product overview
              </a>
            </section>
          )}

          {buildingError && (
            <div role="alert" className="alert-box alert-warn">
              {buildingError}
            </div>
          )}

          <div className="map-shell">
            <div ref={containerRef} className="map-container" aria-label="Disaster situation map" />
            <aside className="map-sidebar">
              <div>
                <h3 style={{ margin: "0 0 0.4rem", fontSize: "0.86rem" }}>Map Legend</h3>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ border: "2px dashed #38bdf8" }} />
                  <span>Event AOI</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ background: "rgba(168,85,247,0.1)", border: "2px dashed #a855f7" }} />
                  <span>{riskLayerLabel} estimates</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ background: "rgba(239,68,68,0.35)", border: "2px solid #ef4444" }} />
                  <span>Affected area (accepted)</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ background: "rgba(245,158,11,0.35)", border: "2px dashed #f59e0b" }} />
                  <span>Affected area (proposed)</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ background: "rgba(148,163,184,0.35)", border: "2px solid #94a3b8" }} />
                  <span>Affected area (rejected)</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ background: "rgba(185,28,28,0.36)", border: "2px solid #b91c1c" }} />
                  <span>Damage candidate (severity-coded)</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ background: "#dc2626", borderRadius: "999px" }} />
                  <span>Roadblock Ahead</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ background: "rgba(56,189,248,0.4)", border: "1.5px solid #38bdf8" }} />
                  <span>Public Building</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ background: "rgba(253,224,71,0.45)", border: "1.5px solid #facc15" }} />
                  <span>Private Building</span>
                </div>
                <div className="legend-item">
                  <span className="legend-swatch" style={{ borderBottom: "3px solid #06b6d4" }} />
                  <span>Suggested Route (Unverified Safety)</span>
                </div>
              </div>

              {showWeather && (
                <div className="map-weather-card">
                  <h3>Live Weather Context</h3>
                  {weatherLoading ? (
                    <p className="muted">Retrieving weather and radar...</p>
                  ) : weather?.weather ? (
                    <>
                      <div className="map-weather-grid">
                        <div><strong>{weather.weather.temperature_c ?? "—"}°C</strong><span>Temperature</span></div>
                        <div><strong>{weather.weather.wind_speed_kmh ?? "—"} km/h</strong><span>Wind</span></div>
                        <div><strong>{weather.weather.rain_mm ?? "—"} mm</strong><span>Rain</span></div>
                      </div>
                      <div className="muted map-source-meta">
                        {weather.weather.source_name}<br />
                        Observed {weather.weather.observed_at}
                      </div>
                    </>
                  ) : (
                    <p className="muted">{weather?.error ?? "Weather unavailable."}</p>
                  )}
                </div>
              )}

              {showDamage && damageObservations.length === 0 && (
                <div className="map-weather-card">
                  <h3>Damage Assessment</h3>
                  <p className="muted">
                    No damage observations are recorded for this event. Imagery and building
                    footprints alone do not constitute a damage assessment.
                  </p>
                </div>
              )}

              <div style={{ borderTop: "1px solid var(--border)", paddingTop: "0.6rem" }}>
                <h3 style={{ margin: "0 0 0.35rem", fontSize: "0.86rem" }}>Clicked Building / Feature</h3>
                {selected ? (
                  <div>
                    <strong>{selected.name}</strong>
                    <div className="muted">{selected.kind}</div>
                    <p style={{ margin: "0.3rem 0" }}>{selected.details}</p>
                    {selected.buildingCostHint && (
                      <div style={{ background: "#fff", padding: "0.5rem", borderRadius: "6px", marginBottom: "0.4rem", border: "1px solid var(--border)", fontSize: "0.8rem" }}>
                        <div className="muted">
                          Parametric Rebuild ({selected.buildingCostHint.ownership} · {selected.buildingCostHint.grossFloorM2} m²):
                        </div>
                        {selected.buildingCostHint.matchedTier && (
                          <div style={{ margin: "0.2rem 0", padding: "0.25rem 0.4rem", background: "#f8fafc", borderRadius: "4px" }}>
                            <strong>Current Match: {selected.buildingCostHint.matchedTier}</strong>
                            <div>Rebuild Total: ₹{(selected.buildingCostHint.matchedRebuildInr ?? 0).toLocaleString()}</div>
                            <div>Timeline: ~{selected.buildingCostHint.matchedRebuildDays ?? 0} days</div>
                          </div>
                        )}
                        <div>Minor Rebuild (15% + debris): ₹{selected.buildingCostHint.minorInr.toLocaleString()}</div>
                        <div>Major Rebuild (50% + debris): ₹{selected.buildingCostHint.majorInr.toLocaleString()}</div>
                        <div>
                          <strong>Full Destroyed Rebuild: ₹{selected.buildingCostHint.destroyedInr.toLocaleString()}</strong>
                          <span className="muted"> (~{selected.buildingCostHint.destroyedRebuildDays}d)</span>
                        </div>
                      </div>
                    )}
                    <div className="btn-group">
                      <DataModeBadge mode={selected.dataMode} />
                      <FreshnessBadge freshness={selected.freshness} />
                    </div>
                  </div>
                ) : (
                  <p className="muted" style={{ margin: 0 }}>
                    Click &ldquo;+ Real Buildings&rdquo; then click any building on the satellite map to inspect its real footprint &amp; repair cost.
                  </p>
                )}
              </div>
            </aside>
          </div>

          {damageCost && (
            <div style={{ marginTop: "0.85rem", borderTop: "1px solid var(--border)", paddingTop: "0.75rem" }}>
              <div className="toolbar">
                <div>
                  <h3 style={{ margin: 0 }}>
                    Every-Building Damage Loss &amp; Rebuild Budget ({damageCost.currency})
                  </h3>
                  <span className="muted">
                    {damageCost.assumptions[1] ?? damageCost.assumptions[0]} · {damageCost.limitations[0]}
                  </span>
                </div>
                <div className="btn-group">
                  <select aria-label="Damage tier assumption" value={damageTierOverride} onChange={(e) => setDamageTierOverride(e.target.value)}>
                    <option value="">Auto by Flood Overlap</option>
                    <option value="minor-damage">Scenario: All Minor Damage (15%)</option>
                    <option value="major-damage">Scenario: All Major Damage (50%)</option>
                    <option value="destroyed">Scenario: All Destroyed (100%)</option>
                  </select>
                  <input
                    type="number"
                    step="0.1"
                    min="0.2"
                    max="5"
                    aria-label="Regional cost multiplier"
                    value={costIndex}
                    onChange={(e) => setCostIndex(e.target.value)}
                    style={{ width: "68px", padding: "0.3rem" }}
                  />
                  <button type="button" className="btn btn-sm" onClick={() => void handleEstimateDamageCost()}>
                    Recalculate
                  </button>
                </div>
              </div>

              <div className="grid">
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="muted">Scanned Structures</div>
                  <div className="stat-value">
                    {damageCost.summary.buildings_and_facilities_count} ({damageCost.summary.damaged_buildings_count} impacted)
                  </div>
                </div>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="muted">Public + Roads Damage</div>
                  <div className="stat-value">
                    ₹{(damageCost.summary.public_buildings_cost + damageCost.summary.road_infrastructure_cost).toLocaleString()}
                  </div>
                </div>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="muted">Private Buildings Damage</div>
                  <div className="stat-value">₹{damageCost.summary.private_buildings_cost.toLocaleString()}</div>
                </div>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="muted">Total Rebuild Needed (+ Debris)</div>
                  <div className="stat-value">₹{damageCost.summary.total_rebuild_cost.toLocaleString()}</div>
                </div>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="muted">Full Map Value (if 100% Destroyed)</div>
                  <div className="stat-value">₹{damageCost.summary.total_full_replacement_value.toLocaleString()}</div>
                </div>
              </div>

              <div className="btn-group" style={{ marginTop: "0.65rem" }}>
                {(
                  [
                    ["all", `All Assets (${damageCost.buildings.length})`],
                    ["damaged", `Impacted Only (${damageCost.summary.damaged_buildings_count})`],
                    ["public", "Public"],
                    ["private", "Private"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    className={`pill-toggle ${buildingFilter === key ? "on" : ""}`}
                    onClick={() => setBuildingFilter(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <div className="table-wrap" style={{ marginTop: "0.5rem", maxHeight: "280px", overflowY: "auto" }}>
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Asset</th>
                      <th scope="col">Ownership</th>
                      <th scope="col">Gross Area</th>
                      <th scope="col">Tier</th>
                      <th scope="col">Damage Loss</th>
                      <th scope="col">Rebuild (+ Debris)</th>
                      <th scope="col">Est. Days</th>
                      <th scope="col">Full New-Build Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {damageCost.buildings
                      .filter((b) => {
                        if (buildingFilter === "damaged") return b.damage_tier !== "no-damage";
                        if (buildingFilter === "public") return b.ownership === "public";
                        if (buildingFilter === "private") return b.ownership === "private";
                        return true;
                      })
                      .map((b) => (
                        <tr key={b.id}>
                          <td>
                            <strong>{b.name}</strong>
                            <div className="muted" style={{ fontSize: "0.75rem" }}>
                              {b.asset_class}
                              {b.matched_flood_sector ? ` · ${b.matched_flood_sector}` : ""}
                            </div>
                          </td>
                          <td>
                            <span className={b.ownership === "public" ? "badge badge-ok" : "badge badge-neutral"}>{b.ownership}</span>
                          </td>
                          <td>
                            {b.gross_floor_m2} m² ({b.levels}F)
                          </td>
                          <td>
                            <span className={badgeClassForValue(b.damage_tier)}>{b.damage_tier}</span>
                          </td>
                          <td>₹{b.estimated_damage_cost.toLocaleString()}</td>
                          <td>
                            <strong>₹{b.rebuild_cost_total.toLocaleString()}</strong>
                          </td>
                          <td>{b.estimated_rebuild_days > 0 ? `${b.estimated_rebuild_days} d` : "—"}</td>
                          <td>₹{b.full_replacement_cost.toLocaleString()}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Type</th>
                <th scope="col">Name</th>
                <th scope="col">Details</th>
                <th scope="col">Provenance</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Event AOI</td>
                <td>{event.name}</td>
                <td>
                  {event.status} ({event.hazard_type})
                </td>
                <td>
                  {event.data_mode} · {event.freshness} · {event.source_name}
                </td>
              </tr>
              {areas.map((a) => (
                <tr key={a.id}>
                  <td>Affected Area</td>
                  <td>{a.name}</td>
                  <td>
                    {a.review_status} · {(a.area_m2 / 1_000_000).toFixed(2)} km²
                  </td>
                  <td>
                    {a.data_mode} · {a.freshness}
                  </td>
                </tr>
              ))}
              {referenceLayers.map((l) => (
                <tr key={l.id}>
                  <td>{l.layer_type}</td>
                  <td>{l.name}</td>
                  <td>{JSON.stringify(l.properties)}</td>
                  <td>
                    {l.data_mode} · {l.freshness}
                  </td>
                </tr>
              ))}
              {teams.map((t) => (
                <tr key={t.id}>
                  <td>Team</td>
                  <td>
                    {t.callsign} ({t.name})
                  </td>
                  <td>
                    {t.status} · cap {t.capacity}
                  </td>
                  <td>
                    {t.data_mode} · {t.location_freshness}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
