export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
    request_id?: string;
  };
}

export class ApiClientError extends Error {
  code: string;
  status: number;
  details: Record<string, unknown>;
  requestId?: string;

  constructor(status: number, envelope: ApiErrorEnvelope["error"]) {
    super(envelope.message);
    this.status = status;
    this.code = envelope.code;
    this.details = envelope.details ?? {};
    this.requestId = envelope.request_id;
  }
}

export interface UserInfo {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  roles: string[];
}

export interface AuthSessionResponse {
  access_token: string;
  token_type: string;
  user: UserInfo;
  data_mode: string;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  data_mode_default: string;
  timestamp: string;
}

export interface ReadinessResponse {
  status: "ready" | "not_ready";
  checks: {
    database: string;
    dialect?: string;
    postgis: string;
    postgis_version?: string | null;
    error?: string;
  };
  capabilities: CapabilitiesResponse;
  timestamp: string;
}

export interface CapabilityEntry {
  state: string;
  model_version?: string | null;
  solver?: string | null;
  provider?: string | null;
  mode?: string;
  note?: string;
}

export type CapabilitiesResponse = Record<string, CapabilityEntry>;

export interface EventRecord {
  id: string;
  name: string;
  hazard_type: string;
  status: string;
  area_of_interest: GeoJSON.GeoJsonObject;
  started_at: string;
  observed_at: string | null;
  received_at: string;
  freshness: string;
  source_name: string;
  data_mode: string;
  description: string | null;
  limitations: string[];
  version: number;
}

export interface ReferenceLayerRecord {
  id: string;
  event_id: string;
  layer_type: string;
  name: string;
  geometry: GeoJSON.GeoJsonObject;
  properties: Record<string, unknown>;
  data_mode: string;
  source_name: string;
  observed_at: string | null;
  freshness: string;
  licence?: string | null;
}

export interface EvidenceRecord {
  id: string;
  event_id: string;
  kind: string;
  filename: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  storage_ref: string;
  data_mode: string;
  source_name: string;
  captured_at: string | null;
  observed_at: string | null;
  freshness: string;
  upload_status: string;
  created_at: string;
}

export interface AnalysisJobRecord {
  id: string;
  event_id: string;
  job_type: string;
  status: string;
  progress: number;
  capability: string;
  message: string | null;
  model_version: string | null;
  created_at: string;
}

export interface CustomRouteResponse {
  status: string;
  provider: string;
  rerouted: boolean;
  geometry: GeoJSON.GeoJsonObject | null;
  blocked_geometry: GeoJSON.GeoJsonObject | null;
  distance_m: number | null;
  eta_minutes: number | null;
  closures_used: Array<{
    segment_name?: string;
    notes?: string;
    observed_at?: string;
    longitude?: number;
    latitude?: number;
  }>;
  steps: string[];
  source_name: string;
  freshness: string;
  caveats: string[];
}

export interface DamageCostResponse {
  calculation_method: string;
  currency: string;
  regional_cost_index: number;
  summary: {
    buildings_and_facilities_count: number;
    damaged_buildings_count: number;
    unaffected_buildings_count: number;
    roads_count: number;
    public_buildings_cost: number;
    private_buildings_cost: number;
    road_infrastructure_cost: number;
    total_estimated_cost: number;
    total_rebuild_cost: number;
    total_full_replacement_value: number;
  };
  buildings: Array<{
    id: string;
    name: string;
    asset_class: string;
    ownership: string;
    footprint_m2: number;
    levels: number;
    gross_floor_m2: number;
    unit_rate_per_m2: number;
    damage_tier: string;
    matched_flood_sector?: string | null;
    full_replacement_cost: number;
    estimated_damage_cost: number;
    structural_rebuild_cost: number;
    mep_finishing_cost: number;
    debris_clearance_cost: number;
    rebuild_cost_total: number;
    estimated_rebuild_days: number;
    source_name: string;
  }>;
  roads: Array<{
    id: string;
    name: string;
    length_km: number;
    damage_tier: string;
    estimated_damage_cost: number;
    rebuild_cost_total: number;
  }>;
  assumptions: string[];
  limitations: string[];
}

export interface AgentReport {
  agent_name: string;
  role: string;
  status: string;
  findings: string[];
  recommendation: string;
}

export interface AssistantResponse {
  label: string;
  mode: string;
  prompt_version: string;
  model_used: string;
  answer: string;
  agents?: AgentReport[];
  reasoning_chain: string[];
  next_steps: string[];
}

export interface DamageObservationRecord {
  id: string;
  event_id: string;
  geometry: GeoJSON.GeoJsonObject;
  category: string;
  severity: string;
  confidence: number | null;
  model_version: string;
  review_state: string;
  data_mode: string;
  source_name: string;
  freshness: string;
}

export interface WeatherFeedResponse {
  status: string;
  provider: string;
  weather: {
    data_mode: string;
    source_name: string;
    observed_at: string;
    freshness: string;
    precipitation_mm: number | null;
    rain_mm: number | null;
    precipitation_24h_forecast_mm: number | null;
    temperature_c: number | null;
    wind_speed_kmh: number | null;
    limitations: string[];
  } | null;
  error: string | null;
}

export interface ProviderStatusRecord {
  name: string;
  provider: string;
  status: string;
  freshness_policy: string;
}

export interface AffectedAreaRecord {
  id: string;
  event_id: string;
  analysis_job_id: string | null;
  name: string;
  geometry: GeoJSON.GeoJsonObject;
  area_class: string;
  severity_level: number | null;
  access_isolation_score: number | null;
  area_m2: number;
  confidence: number | null;
  review_status: string;
  is_original_model_output: boolean;
  parent_area_id: string | null;
  review_notes: string | null;
  model_version: string | null;
  limitations: string[];
  data_mode: string;
  source_name: string;
  freshness: string;
}

export interface ImpactRecord {
  id: string;
  area_id: string;
  population_estimate: number | null;
  facility_counts: Record<string, number> | null;
  calculation_method: string;
  reference_date: string | null;
  spatial_resolution: string | null;
  coverage: number;
  limitations: string[];
  data_mode: string;
  source_name: string;
  freshness: string;
}

export interface RiskRecord {
  id: string;
  area_id: string | null;
  geometry: GeoJSON.GeoJsonObject;
  score: number | null;
  category: string;
  horizon_start: string;
  horizon_end: string;
  factors: Record<string, unknown>;
  model_version: string;
  limitations: string[];
  data_mode: string;
  freshness: string;
}

export interface PriorityRecord {
  id: string;
  area_id: string;
  area_name: string;
  score: number | null;
  rank: number | null;
  status: "scored" | "unscored";
  components: Record<string, { score: number | null; weight: number; known: boolean; effective_weight?: number }>;
  coverage: number;
  method_version: string;
  data_mode: string;
  limitations: string[];
  is_overridden: boolean;
  overridden_score: number | null;
  overridden_rank: number | null;
  override_reason: string | null;
}

export interface ResourceTypeRecord {
  id: string;
  name: string;
  unit: string;
  category: string;
  currency: string;
  default_unit_cost: number | null;
  is_integer_unit: boolean;
}

export interface DepotRecord {
  id: string;
  name: string;
  geometry: GeoJSON.GeoJsonObject;
  status: string;
  data_mode: string;
}

export interface InventoryRecord {
  id: string;
  depot_id: string;
  depot_name: string;
  resource_type_id: string;
  resource_name: string;
  unit: string;
  quantity: number;
  reserved_quantity: number;
  available_quantity: number;
  unit_cost: number;
  currency: string;
  version: number;
}

export interface DemandRecord {
  id: string;
  area_id: string;
  area_name: string;
  resource_type_id: string;
  resource_name: string;
  requested_quantity: number;
  priority_weight: number;
  assumptions: string | null;
}

export interface OptimisationRunRecord {
  id: string;
  scenario_name: string;
  algorithm: string;
  solver_version: string;
  solver_status: string;
  cost_total: number;
  supply_cost_total: number;
  transport_cost_total: number;
  currency: string;
  budget: number | null;
  assumptions: string[];
  limitations: string[];
  input_snapshot_hash: string;
  is_saved_plan: boolean;
  data_mode: string;
  created_at: string;
  allocations: Array<{
    id: string;
    depot_id: string | null;
    depot_name: string;
    area_id: string;
    area_name: string;
    resource_type_id: string;
    resource_name: string;
    unit: string;
    quantity: number;
    unmet_quantity: number;
    supply_cost: number;
    transport_cost: number;
    rationale: string | null;
  }>;
}

export interface TeamRecord {
  id: string;
  name: string;
  callsign: string;
  capabilities: string[];
  capacity: number;
  status: string;
  last_location: GeoJSON.GeoJsonObject;
  last_location_at: string | null;
  location_freshness: string;
  contact_ref: string | null;
  data_mode: string;
}

export interface TaskRecord {
  id: string;
  area_id: string;
  area_name: string;
  task_type: string;
  title: string;
  priority: number;
  required_capability: string;
  required_people: number;
  status: string;
}

export interface AssignmentRecord {
  id: string;
  team_id: string;
  team_callsign: string;
  team_name: string;
  task_id: string;
  task_title: string;
  status: string;
  decision_reason: string | null;
  rationale: string;
  exclusions_summary: Array<{ team_id: string; callsign: string; reason: string }>;
  version: number;
}

export interface RouteRecord {
  id: string;
  assignment_id: string;
  geometry: GeoJSON.GeoJsonObject | null;
  provider: string;
  graph_version: string | null;
  distance_m: number | null;
  eta_minutes: number | null;
  closures_used: Array<{ segment_name?: string; notes?: string; observed_at?: string }>;
  generated_at: string;
  source_name: string;
  freshness: string;
  caveats: string[];
  review_status: string;
}

export interface AlertRecord {
  id: string;
  audience: string;
  channel: string;
  language: string;
  title: string;
  body: string;
  source_facts: string[];
  data_mode: string;
  expires_at: string;
  status: string;
  message_hash: string | null;
  provider_mode: string;
  deliveries: Array<{
    id: string;
    provider: string;
    idempotency_key: string;
    result: string;
    sent_at: string;
    external_id: string | null;
  }>;
  created_at: string;
}

export interface ObservationRecord {
  id: string;
  observation_type: string;
  geometry: GeoJSON.GeoJsonObject;
  value: number | null;
  unit: string | null;
  notes: string | null;
  observed_at: string;
  source_name: string;
  data_mode: string;
  freshness: string;
}

export interface AuditRecord {
  id: string;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  timestamp: string;
  request_id: string | null;
  reason: string | null;
  after_state: Record<string, unknown> | null;
}

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

const TOKEN_STORAGE_KEY = "sdp_access_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  acceptStatuses: number[] = [200, 201, 202]
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!acceptStatuses.includes(response.status)) {
    let parsed: ApiErrorEnvelope | null = null;
    try {
      parsed = (await response.json()) as ApiErrorEnvelope;
    } catch {
      parsed = null;
    }
    if (parsed?.error) {
      throw new ApiClientError(response.status, parsed.error);
    }
    throw new Error(`HTTP ${response.status} from ${path}`);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => requestJson<HealthResponse>("/health"),
  ready: () => requestJson<ReadinessResponse>("/ready", {}, [200, 503]),
  capabilities: () => requestJson<CapabilitiesResponse>("/capabilities"),
  providersStatus: () =>
    requestJson<{ items: ProviderStatusRecord[]; timestamp: string }>("/providers/status"),
  login: (email: string, password: string) =>
    requestJson<AuthSessionResponse>("/auth/session", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  demoLogin: (role: string) =>
    requestJson<AuthSessionResponse>("/auth/demo-session", {
      method: "POST",
      body: JSON.stringify({ role }),
    }),
  me: () => requestJson<{ user: UserInfo; enable_demo_auth: boolean; data_mode_default: string }>("/auth/me"),
  logout: () => requestJson<{ status: string }>("/auth/session", { method: "DELETE" }),

  listEvents: () => requestJson<{ items: EventRecord[] }>("/events"),
  listIdmcEvents: (q?: string) =>
    requestJson<{
      items: Array<{
        source_event_id: string;
        name: string;
        observed_at: string;
        reported_displacement_figure: number;
        locations: string[];
      }>;
      total: number;
    }>(`/datasets/idmc-flood-events${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  importIdmcEvent: (sourceEventId: string) =>
    requestJson<EventRecord>(`/datasets/idmc-flood-events/${encodeURIComponent(sourceEventId)}/import`, {
      method: "POST",
    }),
  getEvent: (id: string) => requestJson<EventRecord>(`/events/${id}`),
  createEvent: (payload: Record<string, unknown>) =>
    requestJson<EventRecord>("/events", { method: "POST", body: JSON.stringify(payload) }),
  updateEvent: (id: string, payload: Record<string, unknown>) =>
    requestJson<EventRecord>(`/events/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  archiveEvent: (id: string) =>
    requestJson<EventRecord>(`/events/${id}/archive`, { method: "POST" }),
  listReferenceLayers: (eventId: string) =>
    requestJson<{ items: ReferenceLayerRecord[] }>(`/events/${eventId}/reference-layers`),
  createReferenceLayer: (eventId: string, payload: Record<string, unknown>) =>
    requestJson<ReferenceLayerRecord>(`/events/${eventId}/reference-layers`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listEvidence: (eventId: string) =>
    requestJson<{ items: EvidenceRecord[] }>(`/events/${eventId}/evidence`),
  uploadEvidence: (eventId: string, formData: FormData) =>
    requestJson<EvidenceRecord>(`/events/${eventId}/evidence`, { method: "POST", body: formData }),
  fetchEvidenceBlobUrl: async (evidenceId: string): Promise<string> => {
    const token = getStoredToken();
    const headers = new Headers();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const resp = await fetch(`${API_BASE_URL}/evidence/${evidenceId}/content`, { headers });
    if (!resp.ok) throw new Error(`Unable to load evidence (${resp.status})`);
    const blob = await resp.blob();
    return URL.createObjectURL(blob);
  },

  listAnalysisJobs: (eventId: string) =>
    requestJson<{ items: AnalysisJobRecord[] }>(`/events/${eventId}/analysis-jobs`),
  startAnalysisJob: (eventId: string, payload: Record<string, unknown>) =>
    requestJson<AnalysisJobRecord>(`/events/${eventId}/analysis-jobs`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listAffectedAreas: (eventId: string) =>
    requestJson<{ items: AffectedAreaRecord[] }>(`/events/${eventId}/affected-areas`),
  reviewAffectedArea: (areaId: string, payload: Record<string, unknown>) =>
    requestJson<AffectedAreaRecord>(`/affected-areas/${areaId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listDamageObservations: (eventId: string) =>
    requestJson<{ items: DamageObservationRecord[] }>(`/events/${eventId}/damage-observations`),
  reviewDamageObservation: (obsId: string, action: "accept" | "reject", notes?: string) =>
    requestJson<DamageObservationRecord>(`/damage-observations/${obsId}/review`, {
      method: "POST",
      body: JSON.stringify({ action, notes }),
    }),

  runImpact: (eventId: string) =>
    requestJson<{ items: ImpactRecord[] }>(`/events/${eventId}/impact-assessments`, { method: "POST" }),
  listImpact: (eventId: string) =>
    requestJson<{ items: ImpactRecord[] }>(`/events/${eventId}/impact-assessments`),
  runRisk: (eventId: string) =>
    requestJson<{ items: RiskRecord[] }>(`/events/${eventId}/risk-estimates`, { method: "POST" }),
  listRisk: (eventId: string) =>
    requestJson<{ items: RiskRecord[] }>(`/events/${eventId}/risk-estimates`),
  computePriorities: (eventId: string) =>
    requestJson<{ items: PriorityRecord[] }>(`/events/${eventId}/priorities`, { method: "POST" }),
  listPriorities: (eventId: string) =>
    requestJson<{ items: PriorityRecord[] }>(`/events/${eventId}/priorities`),
  overridePriority: (assessmentId: string, payload: Record<string, unknown>) =>
    requestJson<PriorityRecord>(`/priority-assessments/${assessmentId}/override`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listResourceTypes: () => requestJson<{ items: ResourceTypeRecord[] }>("/resource-types"),
  listDepots: () => requestJson<{ items: DepotRecord[] }>("/depots"),
  listInventory: () => requestJson<{ items: InventoryRecord[] }>("/inventory"),
  patchInventory: (id: string, payload: Record<string, unknown>) =>
    requestJson<InventoryRecord>(`/inventory/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  listDemands: (eventId: string) => requestJson<{ items: DemandRecord[] }>(`/events/${eventId}/demands`),
  createDemand: (eventId: string, payload: Record<string, unknown>) =>
    requestJson<DemandRecord>(`/events/${eventId}/demands`, { method: "POST", body: JSON.stringify(payload) }),
  listOptimisationRuns: (eventId: string) =>
    requestJson<{ items: OptimisationRunRecord[] }>(`/events/${eventId}/optimisation-runs`),
  runOptimisation: (eventId: string, payload: Record<string, unknown>) =>
    requestJson<OptimisationRunRecord>(`/events/${eventId}/optimisation-runs`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  savePlan: (runId: string, payload: Record<string, unknown>) =>
    requestJson<OptimisationRunRecord>(`/optimisation-runs/${runId}/save-plan`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listTeams: () => requestJson<{ items: TeamRecord[] }>("/teams"),
  createTeam: (payload: Record<string, unknown>) =>
    requestJson<TeamRecord>("/teams", { method: "POST", body: JSON.stringify(payload) }),
  listTasks: (eventId: string) => requestJson<{ items: TaskRecord[] }>(`/events/${eventId}/tasks`),
  createTask: (eventId: string, payload: Record<string, unknown>) =>
    requestJson<TaskRecord>(`/events/${eventId}/tasks`, { method: "POST", body: JSON.stringify(payload) }),
  proposeAssignments: (eventId: string, payload: Record<string, unknown>) =>
    requestJson<{ items: AssignmentRecord[]; uncovered_tasks: Array<{ task_id: string; title: string; exclusions: Array<{ callsign: string; reason: string }> }> }>(
      `/events/${eventId}/assignment-proposals`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  listAssignments: (eventId: string) =>
    requestJson<{ items: AssignmentRecord[] }>(`/events/${eventId}/team-assignments`),
  approveAssignment: (id: string, version: number, reason: string) =>
    requestJson<AssignmentRecord>(`/team-assignments/${id}/approve`, {
      method: "POST",
      headers: { "If-Match": String(version) },
      body: JSON.stringify({ reason }),
    }),
  declineAssignment: (id: string, version: number, reason: string) =>
    requestJson<AssignmentRecord>(`/team-assignments/${id}/decline`, {
      method: "POST",
      headers: { "If-Match": String(version) },
      body: JSON.stringify({ reason }),
    }),
  suggestRoute: (assignmentId: string) =>
    requestJson<RouteRecord>(`/team-assignments/${assignmentId}/route`, { method: "POST" }),
  listRoutes: (eventId: string) => requestJson<{ items: RouteRecord[] }>(`/events/${eventId}/routes`),
  computeCustomRoute: (
    eventId: string,
    payload: { origin_lon: number; origin_lat: number; dest_lon: number; dest_lat: number; avoid_closures?: boolean }
  ) =>
    requestJson<CustomRouteResponse>(`/events/${eventId}/routes/custom`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  estimateDamageCost: (
    eventId: string,
    payload: {
      buildings: Array<Record<string, unknown>>;
      regional_cost_index?: number;
      override_damage_tier?: string | null;
    }
  ) =>
    requestJson<DamageCostResponse>(`/events/${eventId}/damage-cost-estimate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  askAssistant: (eventId: string, question: string) =>
    requestJson<AssistantResponse>(`/events/${eventId}/assistant`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
  verifyRoute: (routeId: string, reviewStatus: "verified" | "rejected") =>
    requestJson<RouteRecord>(`/routes/${routeId}/verify`, {
      method: "POST",
      body: JSON.stringify({ review_status: reviewStatus }),
    }),

  listAlerts: (eventId: string) => requestJson<{ items: AlertRecord[] }>(`/events/${eventId}/alerts`),
  createAlert: (eventId: string, payload: Record<string, unknown>) =>
    requestJson<AlertRecord>(`/events/${eventId}/alerts`, { method: "POST", body: JSON.stringify(payload) }),
  approveAlert: (alertId: string, reason?: string) =>
    requestJson<AlertRecord>(`/alerts/${alertId}/approve`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  sendAlert: (alertId: string, payload: { idempotency_key: string; confirm_send: boolean; confirmation_phrase: string }) =>
    requestJson<AlertRecord>(`/alerts/${alertId}/send`, { method: "POST", body: JSON.stringify(payload) }),
  cancelAlert: (alertId: string, reason?: string) =>
    requestJson<AlertRecord>(`/alerts/${alertId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  listObservations: (eventId: string) =>
    requestJson<{ items: ObservationRecord[]; last_updated_at: string }>(`/events/${eventId}/observations`),
  getWeather: (eventId: string) => requestJson<WeatherFeedResponse>(`/events/${eventId}/weather`),
  createObservation: (eventId: string, payload: Record<string, unknown>) =>
    requestJson<ObservationRecord>(`/events/${eventId}/observations`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listAuditLog: () => requestJson<{ items: AuditRecord[] }>("/audit-log"),
  listModels: () =>
    requestJson<{
      items: Array<{ id: string; name: string; version: string; task: string; status: string; limitations: string[] | null }>;
    }>("/models"),
};
