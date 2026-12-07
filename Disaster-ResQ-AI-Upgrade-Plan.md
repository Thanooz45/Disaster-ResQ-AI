# Disaster-ResQ-AI Project Upgrade Plan

**Project:** Disaster Intelligence, Cost Optimisation and Emergency Response System  
**Research alignment:** NRSC/ISRO RESPOND Basket 2026, `RES-NRSC-2026-002`  
**Plan date:** 7 December 2026  
**Purpose:** A buildable upgrade blueprint for the existing Disaster-ResQ-AI project and its panel demonstration.

> **Evidence note:** The repository’s public README and the referenced conversation were reviewed. The README describes the project scope, stack, layout, decision-support boundary and demo mode. This workspace does not contain a checkout of the code, so this document does not claim that README-listed capabilities have been independently verified in code or are production-ready. Items marked “README-documented” are repository claims; items marked “proposed” are planned upgrades. Confirm each implementation against the code and its tests before presenting it as implemented.

## 1. Executive summary

Disaster-ResQ-AI is documented as a flood-focused decision-support platform for disaster evidence intake, affected-area mapping, impact and priority scoring, cost-optimised resource planning, and human-approved response coordination. Its documented stack is React, Vite, TypeScript, Leaflet, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL/PostGIS, OR-Tools, NetworkX and Shapely, with Docker-based development/deployment support. The README also describes a fictional `Demo Kalindi Basin Flood` scenario and a boundary that the application must not autonomously dispatch emergency services, certify a route as safe, or issue external public alerts without explicit approval and an enabled integration.

The upgrade should preserve that decision-support boundary while adding two distinct operating modes:

1. **Manual Simulation Mode** for repeatable demonstrations and response-planning exercises. An authorized user creates a fictional cyclone, flood, earthquake, landslide or fire scenario, draws affected polygons, assigns red/yellow/green severity, places rescue and medical camps, marks road conditions, and generates routes and resource recommendations.
2. **Live Monitoring Mode** for ingesting real observations and alerts from configured sources. Monitoring should be described as periodic/event-driven ingestion with source timestamps and freshness indicators, not as guaranteed continuous or instant surveillance. Every model finding remains a reviewable observation until a human officer validates it.

The research-aligned core is a modular multimodal Earth-observation and geospatial decision-support pipeline: ingest multi-temporal satellite and optional UAV inputs; detect affected areas and damage to buildings, roads and critical infrastructure; fuse those outputs with roads, population, facilities and available resources; then produce explainable priorities, accessibility assessments, routes and allocation recommendations for officer approval. The official brief calls for an agentic AI framework, specialized image interpretation, damage analysis, spatial reasoning and prioritization agents, and dynamic emergency resource allocation. It does not require unsupervised control of real response operations.

## 2. Current documented capabilities and gaps

### 2.1 Capability status

| Area | Evidence/status | What can safely be claimed now | Upgrade or verification needed |
|---|---|---|---|
| Product scope | README-documented | Flood evidence intake, affected-area mapping, impact/priority scoring, Phase 1 cost-optimised resource planning and Phase 2 human-approved response coordination are the stated project scope. | Inspect routes, services, UI and tests to confirm actual implementation and completeness. |
| Decision-support boundary | README-documented | The documented boundary disallows autonomous dispatch, route-safety certification and external public alerts without approval and enabled integration. | Preserve this as a system invariant in APIs, permissions and UI. |
| Frontend and map | README-documented | React + Vite + TypeScript + plain CSS + Leaflet are listed. | Verify actual layers, drawing/editing tools, responsive behaviour and map data attribution. |
| Backend | README-documented | FastAPI, Pydantic v2, SQLAlchemy 2 and Alembic are listed. | Verify implemented endpoints, validation, migrations and service boundaries. |
| Geospatial and optimization | README-documented | OR-Tools, NetworkX and Shapely are listed. | Verify objective functions, graph costs, road-closure handling, constraints and repeatability. |
| Database | README-documented | Docker quick start uses PostgreSQL + PostGIS; local quick start documents SQLite. | Verify spatial schema, indexes, migrations, seed data and DB parity. |
| Demo authentication | README-documented, limited | README says local demo mode can seed a fictional scenario when `ENABLE_DEMO_AUTH=true` and `DATA_MODE_DEFAULT=demo`. | This does not establish a production login, password lifecycle, session security or four-role authorization. Verify before describing authentication as complete. |
| Demo scenario | README-documented | A fictional `Demo Kalindi Basin Flood` is named as a seed scenario. | Verify seed data, scenario reset, map layers, and whether route/resource planning actually runs. |
| Satellite/UAV ingestion | Not established in reviewed README | No implemented ingestion or trained model can be confirmed from the README. | Add provider adapters, metadata/provenance, imagery processing and optional UAV video pipeline. |
| Disaster detection/damage AI | Not established in reviewed README | The project scope is decision support; no model performance is documented in the reviewed README. | Treat models as research modules; define validation datasets and metrics before making accuracy claims. |
| Live monitoring and alerts | Not established in reviewed README | No live data integration or operational alert service is confirmed. | Add source adapters, polling/event schedules, freshness/error status and human-reviewed alert workflow. |
| Multi-disaster coverage | Gap/proposed | Current README describes flood-focused scope. | Expand deliberately in phases; cyclone, earthquake, landslide and wildfire require distinct data and models. |
| Four-role RBAC | Not verified | Four user roles were recommended in the referenced conversation. | Implement backend-enforced role and resource-level permissions; do not infer completeness from demo auth. |
| Six map integrations | Proposal from referenced conversation | The conversation proposed satellite imagery, weather radar, flood risk, emergency resources, rescue routes and terrain/topography views. | Treat each external data feed as optional and provider-dependent; add attribution, terms, freshness and offline fallback. |

### 2.2 Verification checklist for the repository owner

Before marking a row “implemented,” inspect the corresponding code and demonstrate it end-to-end:

- Confirm the four role identities and protected API scopes; test unauthorized requests at the backend.
- Confirm database entities, migrations and spatial indexes in PostGIS; verify the local SQLite path does not silently omit required spatial operations.
- Run the documented backend test command and frontend build check from the README.
- Trace evidence intake through map display, impact scoring, allocation proposal, officer review and audit history.
- Confirm the road graph source, closure representation, route cost model and how the interface labels route uncertainty.
- Confirm the demo scenario is synthetic, repeatable and resettable, with no real alert dispatch.

## 3. Alignment with RESPOND Basket 2026

The closest match is **NRSC topic `RES-NRSC-2026-002`, “A Multimodal Agentic AI Framework for Autonomous Disaster Situation Assessment, Damage Analysis, and Dynamic Emergency Resource Allocation.”** The brief describes multi-temporal and multisource remote sensing, satellite imagery and optional UAV imagery; integration with roads, population distribution, critical facilities and response resources; specialized agents for image interpretation, damage analysis, spatial reasoning, prioritization and response planning; and explainable recommendations. Its expected deliverables include an agentic framework, disaster detection and damage assessment models for affected areas/buildings/transport/critical infrastructure, agent-based decision support, and dynamic resource allocation with accessible routes.

| Brief element | Project response in this plan | Evidence to produce |
|---|---|---|
| Satellite and optional UAV observations | Pluggable optical/SAR/DEM and UAV ingestion; record time, footprint, resolution, provider, processing level and licence. | Ingestion records, sample scene, provenance panel. |
| Multi-temporal, multisource analysis | Pre/post event comparison and source fusion with explicit missing-data handling. | Before/after map, change layer, source timestamps. |
| Damage assessment | Model outputs for affected area, buildings, roads and critical infrastructure, with confidence and evidence references. | Evaluation report and reviewable feature records. |
| Geospatial context | Road network, population/exposure, hospitals, shelters, critical facilities, camps and resource inventory. | Map layers and spatial joins used by a scenario. |
| Specialized agents | Bounded workflow agents for imagery, damage, context, access, prioritization and allocation. | Trace showing inputs, tool calls, outputs, citations/evidence, confidence and human decisions. |
| Explainable recommendations | Human-readable “why this area/resource/route” explanation with data provenance and uncertainty. | Recommendation detail panel and audit record. |
| Dynamic resource allocation | Constraint-based optimization that produces a proposal and alternatives, never a dispatch command. | Allocation plan with constraints, objective and officer approval. |

**Scope caution:** “Autonomous” in the research topic describes an AI framework and its analysis/planning capability. The project should implement autonomous processing and recommendation generation inside a controlled workflow, while retaining human authority for high-impact operational actions. The plan is aligned with the brief; it does not imply NRSC/ISRO endorsement, access to ISRO data, or a funded RESPOND project.

## 4. Product modes and workflows

### 4.1 Manual Disaster Simulation Mode

This is the reliable panel-demo path and must work without internet, live satellite data, or external dispatch integrations.

1. Officer or Admin selects **Create simulation**, names the scenario, chooses a disaster type and area, and sets a fictional event time.
2. User draws a rectangle or polygon for the event footprint and one or more affected zones. The map supports edit, undo, redo and delete.
3. User marks zone severity and status: **Red / critical**, **Yellow / moderate**, **Green / lower impact or usable staging area**. The legend explains that these are scenario labels, not universal official thresholds.
4. User adds affected sites, estimated people needing assistance, building/road reports, hospitals, shelters, a **medical camp** and one or more **rescue staging camps**. Each camp records capacity, supplies, staff, vehicle/team availability and operating status.
5. User marks road segments **open / restricted / blocked / unknown**, or uses seeded fictional closure data. Unknown roads are not treated as safe.
6. The system computes candidate routes from rescue camps to zones and from zones to medical camps, using only the scenario road graph and declared assumptions. It highlights alternatives and unreachable locations.
7. A recommendation workflow ranks zones and proposes assignments. The officer reviews evidence, constraints, route freshness, resource limits and uncertainty, then approves, edits or rejects.
8. Rescue teams see only approved assignments, route guidance and safety caveats. They can acknowledge, update status, report a closure or submit a field observation.
9. The dashboard shows scenario timeline, decisions and audit trail. Reset restores the clean fictional scenario.

**Simulation controls:** pause/resume scenario clock; inject rainfall/wind/flood-depth changes; toggle a road closure; change team/camp capacity; run “recompute”; compare plan versions. Clearly label every simulated layer, notification and result as **SIMULATION**.

### 4.2 Live Monitoring Mode

1. Source connectors retrieve configured observations or receive provider events on a schedule, subject to provider availability and terms.
2. An ingestion service validates schema, timestamps, spatial coverage, licence/attribution, checksums and provenance; invalid or stale inputs are quarantined with an error state.
3. Processing jobs create candidate detections and damage observations. A finding includes model/version, input IDs, inference time, confidence/calibration metadata and quality flags.
4. Verification checks independent/contextual evidence where available (for example rainfall, water level, SAR/optical comparison, trusted field reports). Lack of corroboration is shown, not hidden.
5. The officer receives an in-app alert and reviews a map, evidence panel, data age and explanation. External SMS/email/public notification requires a separately configured provider and explicit human approval.
6. Approved situation records feed route and allocation planning. A human officer approves each operational plan before teams receive assignments.
7. Field updates can revise road status and resource availability; plans are recomputed and re-approved when material assumptions change.

Live mode is not a promise of continuous observation: satellite revisit, clouds, bandwidth, provider latency, API limits and human review affect timeliness. The UI must display **last observation**, **last successful sync**, **source status** and **age** for every dynamic layer.

## 5. Map design and recommended layers

Keep the six integrations raised in the conversation as named layer groups. Use a provider adapter so a tile or data provider can be replaced without changing the domain model. Verify usage terms, attribution, API quotas and offline rights before selecting a provider.

| Map group (six discussed) | Layers and purpose | Notes |
|---|---|---|
| 1. Satellite / Earth observation | Satellite basemap; optical scenes; SAR scenes; pre/post comparison; model detections; optional georeferenced UAV detections/video footprint. | Distinguish basemap tiles from analytically processed imagery. Record acquisition time, cloud/quality mask, resolution and provenance. |
| 2. Weather / radar | Rainfall and radar composite where licensed/available; wind, storm track, forecast and warning overlays. | Show provider and update time; forecasts are not observed truth. Offer a provider-independent fallback. |
| 3. Hazard and risk | Observed/modelled flood extent, flood depth if available, event footprint, predicted risk, fire/landslide/earthquake impact overlays; red/yellow/green scenario zones. | Separate observed, model-estimated and manually drawn geometry with distinct styles and metadata. |
| 4. Emergency resources | Hospitals, clinics, shelters, relief centres, rescue camps, medical camps, depots, vehicles and teams. | Show capacity/availability and timestamp; protect sensitive operational locations with role-based access. |
| 5. Roads and rescue routes | Road graph, road condition/closure, bridges, access constraints, candidate routes, alternatives, route segments and unreachable zones. | A route is a planning estimate, never a safety certification; unknown segments are clearly flagged. |
| 6. Terrain / topography | Elevation/DEM, contours, slope, flow direction/accumulation, river/drainage, land cover and administrative boundaries. | Essential context for flood/landslide interpretation; source resolution and date matter. |

**Additional operational overlays:** population distribution/exposure; buildings and critical infrastructure; incident reports; field observations; evacuation/safe assembly points; jurisdiction boundaries; geocoded alerts; analysis tiles; confidence/uncertainty; map scale, north arrow, legend and source attribution. Do not imply that an open map basemap itself supplies authoritative road closures or facility capacity.

**Map interaction requirements:** layer chooser with opacity and legend; time slider; before/after swipe; feature inspect panel; draw/edit polygon and line; upload GeoJSON; filter by event/status/severity; search/geocode; export approved layers to GeoJSON/CSV/PDF; accessible colours/patterns; responsive layout; scale and coordinate display; attribution; offline/demo tiles or cached static background for the panel demo.

## 6. Roles, permissions and authentication

Use one login flow and server-side role-based access control (RBAC). Roles are assigned by an administrator; users cannot grant themselves operational roles. Enforce tenant/jurisdiction and assignment ownership checks in the backend as well as page navigation.

| Role | Allowed actions | Restricted actions |
|---|---|---|
| **Admin** | Manage user accounts, role assignments, configuration, data-source credentials, reference data, scenario templates, audit review and system health. May view all records where authorized. | Cannot erase audit history or silently approve/dispatch a response on behalf of the duty officer. Secrets are masked and access is audited. |
| **Disaster Management Officer** | Create/manage incidents and simulations; review/validate detections; set zone status; view maps, reports and resources; request analyses; approve/edit/reject response recommendations and assignments; initiate approved notifications if configured. | Cannot administer platform credentials or alter immutable model provenance. High-impact actions require identity, timestamp and reason. |
| **Rescue Team** | View assigned operation, approved task, necessary route and contact details; acknowledge/decline with reason; report status, road conditions, needs and field evidence. | Cannot view unrelated incidents, approve allocations, modify model outputs, manage users or publish public alerts. Offline updates are queued and labelled until synchronized. |
| **Data Analyst** | Upload/ingest authorized imagery and geodata; run analyses; review quality, compare results, annotate/correct candidate features; prepare evidence and reports. | Cannot approve operational response or dispatch teams; cannot change user roles or silently overwrite source observations. Corrections are versioned. |

**Authentication baseline:** hashed passwords via a maintained library or institutional identity provider; MFA for Admin/Officer in production; secure, HttpOnly, SameSite cookies or short-lived access tokens with refresh rotation; session revocation; rate limits and lockout protections; password reset flow; audit log; least privilege; CSRF protection where cookie auth is used. Demo credentials must be fictional, visibly marked, local-only and disabled outside demo configuration. Never store secrets in source control.

## 7. Detection, remote sensing and analysis modules

Treat AI as a collection of measured, versioned analysis services. Each output is a **candidate observation**, not an operational fact.

### 7.1 Ingestion and preprocessing

- **Satellite optical:** scene catalog/search, AOI clipping, cloud/shadow masking, band scaling, co-registration and pre/post pairing.
- **SAR:** calibrated/backscatter products where available, speckle handling, terrain correction and flood/water change signals; explicitly identify whether input is raw or analysis-ready.
- **DEM/terrain:** elevation and slope context, drainage and terrain-derived indicators with resolution/vertical datum metadata.
- **UAV video/stills (optional advanced track):** file validation, frame sampling, object detection, timestamp/GNSS/camera metadata, georeferencing and mission-level QA. Keep the UAV workflow separate from the basic panel demo.
- **Context data:** roads, buildings, administrative boundaries, population grids, hospitals, shelters, utilities and resource inventories.
- Store original inputs immutably or by content-addressed reference; processing products retain lineage to source assets and model/configuration versions.

### 7.2 Model capabilities to evaluate

| Capability | Candidate output | Validation focus |
|---|---|---|
| Affected-area detection | Raster mask or polygon with observation time and confidence | Intersection over Union, precision/recall, boundary quality, event/date generalization. |
| Building damage assessment | Building-level damage class or change score | Per-class precision/recall, calibration, pre/post registration error, geography and sensor shift. |
| Road/bridge impact | Candidate damaged/blocked segment and evidence | Segment-level detection, false closure rate, positional error, timeliness and field verification. |
| Critical infrastructure impact | Affected facility/asset and evidence | Asset coverage, class accuracy, false negative cost and human correction capture. |
| UAV person/livestock detection (optional) | Georeferenced detection point, class, timestamp and confidence | Precision/recall, positional error, edge latency, altitude/lighting robustness and privacy. |
| Hazard-specific analysis | Flood/water, fire scar/smoke, landslide, cyclone impact, earthquake damage candidates | Per-hazard datasets and metrics; do not claim one model works for every hazard. |

Use only datasets with documented rights and suitable labels. Partition validation by event/geography/time to avoid leakage. Report class-specific precision/recall/F1, IoU where relevant, calibration (e.g. reliability/Brier score), inference latency and failure cases. Confidence thresholds are calibrated on validation data; fixed example values such as 70%/90% are not safety guarantees.

## 8. Agentic AI workflow and human safeguards

Agents orchestrate tools and data, but deterministic geospatial and optimization services perform calculations. Every agent has a typed input/output schema, allowed tools, bounded retries/timeouts, provenance requirements and no direct authority to dispatch or send public alerts.

| Agent/service | Responsibility | Output and control |
|---|---|---|
| Intake and Quality Agent | Validate source metadata, coverage, freshness and quality flags. | Accept/quarantine status with reasons; no silent drops. |
| Imagery Interpretation Agent | Select and call appropriate image models; summarize candidate detections. | Features linked to source imagery, model version and confidence. |
| Damage Assessment Agent | Combine detection results into building/road/infrastructure impact candidates. | Versioned damage assessment with evidence and uncertainty. |
| Geospatial Context Agent | Join candidates to roads, population, facilities and resources. | Spatial context and data-age warnings. |
| Verification Agent | Seek corroborating independent evidence and surface contradictions. | Evidence matrix; does not turn lack of evidence into confirmation. |
| Prioritization Agent | Apply transparent, configurable criteria to rank needs. | Score breakdown and rationale; officer can override with reason. |
| Accessibility/Routing Service | Find feasible candidate paths across the current road graph. | Route alternatives, assumed speeds/costs, closures, unknowns and timestamp. |
| Resource Allocation Optimizer | Match demands, teams, supplies, capacity, priorities and travel costs. | Proposed plan, constraints, unmet demand, objective and alternatives. |
| Explanation/Report Agent | Convert structured evidence into concise language and reports. | Grounded summary with links to evidence; no unsupported claims. |
| Workflow Orchestrator | Run the bounded sequence and persist state transitions. | Trace ID and status; pauses for human review at configured gates. |

**Human-in-the-loop gates:**

1. Human validates or rejects a live candidate incident/detection before it becomes a confirmed incident.
2. Officer reviews severity, evidence, conflicting reports, data age and model uncertainty before operational prioritization.
3. Officer approves any resource assignment or change that affects real teams/supplies.
4. Rescue team acknowledges the approved assignment; field-reported closures can trigger a route refresh and officer review.
5. External public messaging or third-party dispatch requires explicit approval, configured integration, preview and audit entry.

The UI must offer **Approve / Edit / Reject / Request more evidence**, capture actor/time/reason, preserve the original AI output and record overrides. A high model confidence must never bypass an approval gate. Provide “AI unavailable” and “data stale” behavior that falls back to manual mapping/planning rather than fabricating a result.

## 9. Routing and resource allocation

### 9.1 Road routing

Represent roads as a directed graph with segment geometry, direction, access class, bridge/tunnel constraints, estimated travel time, source and freshness. Overlay closures or restrictions as time-bounded observations with reporter/source and validation status. Unknown road conditions remain unknown; never silently label them safe.

For each rescue camp to affected-zone route and affected-zone to medical-camp route, compute multiple candidate paths. Cost may combine travel time, distance, severity/closure penalty, vehicle access and uncertainty. Hard-exclude confirmed blocked segments; penalize or flag stale/unknown segments. Show route assumptions, start/end, distance/ETA range, restrictions and alternatives. Any change to graph, closure or resource status invalidates affected plans and prompts recomputation/review.

### 9.2 Resource allocation

Model the decision as a constrained optimization problem (OR-Tools is already README-listed):

- **Inputs:** priority demand per zone, available teams/vehicles/supplies, team skills, camp stock/capacity, operating windows, candidate travel costs, constraints and officer-set policy weights.
- **Objectives:** reduce response time and unmet high-priority demand; balance workload; avoid unsafe/known-inaccessible routes; optionally minimize cost. Make objective weights visible and tunable.
- **Constraints:** each team has capacity and skills; stock cannot go below zero; a team cannot be in two locations simultaneously; facility capacity is respected; route feasibility is considered; preserve minimum reserve if configured.
- **Outputs:** proposed assignments, routes, expected arrival ranges, resource use, unmet demand, constraint violations/infeasibility explanation, alternatives and plan version.

Use deterministic, auditable solver inputs and stable tie-breaking for reproducible demos. The optimizer proposes; officer approval changes the plan status to approved. Dispatch remains an external/manual action unless a separately approved integration exists.

## 10. Target architecture and middleware

```text
React + Leaflet UI
  ├─ role-specific dashboards, incident workspace, simulation controls
  ├─ map layer manager, evidence review, plans and audit timeline
  └─ HTTPS REST API + WebSocket/SSE for status updates
          │
FastAPI API / BFF
  ├─ Authentication + RBAC + request validation
  ├─ Incident, scenario, observation, resource, route and plan services
  ├─ Approval workflow + audit service
  ├─ Source/provider adapters + rate limits + provenance checks
  ├─ Agent workflow orchestrator (bounded tools and human gates)
  └─ Job submission/status and notification preview
          │
  ├─ PostgreSQL + PostGIS (system of record)
  ├─ Object storage (imagery, video, reports, derived assets)
  ├─ Redis/task broker (optional; jobs, caching, rate limits)
  ├─ Worker pool (ingestion, raster/vector processing, ML inference)
  ├─ Geospatial services (GDAL/Rasterio, Shapely, GeoPandas)
  ├─ Routing/optimization (NetworkX; OR-Tools)
  └─ External sources (EO catalogs, weather, basemaps, roads, alerts)
```

**Middleware/services to implement or verify:**

1. **API gateway/middleware:** TLS termination, request IDs, CORS allowlist, payload size limits, schema validation, rate limiting and consistent error responses.
2. **Identity and authorization:** authenticated principal, RBAC dependency, jurisdiction/assignment checks and service-to-service identity.
3. **Provider adapter layer:** one adapter per imagery/weather/map/road source; normalized schemas; retries/backoff; provider health, quotas and cache policy.
4. **Ingestion and provenance:** checksums, source metadata, licence, timestamps, geometry validation, deduplication, quarantine and immutable lineage.
5. **Background job service:** long-running image processing, routing/optimization runs, retry policy, idempotency keys and progress/status endpoint.
6. **Spatial processing service:** clipping, reprojection, raster/vector indexing, spatial joins and tile generation.
7. **Model inference service:** model registry/version, hardware/runtime selection, input validation, confidence and explainability metadata.
8. **Workflow/orchestration service:** state machine, approval pauses, bounded agent tools and trace storage.
9. **Notification service:** in-app by default; external channels disabled until provider, templates, approvals and delivery logs are configured.
10. **Observability and audit:** structured logs, metrics, traces, security events, model/job outcomes and append-only decision history.

Keep large imagery out of ordinary API payloads. Store files in object storage and exchange stable asset IDs, signed short-lived download URLs and metadata. Publish map data as GeoJSON for small features and tiled/vector/raster services for large layers.

## 11. Suggested technology stack

### Existing stack to retain where repository confirms it

| Layer | README-listed choice | Role |
|---|---|---|
| Web client | React, Vite, TypeScript, plain CSS | Dashboard and workflows. |
| Interactive map | Leaflet | Basemaps, overlays, drawing and feature inspection. |
| API | Python FastAPI, Pydantic v2 | REST API and validation. |
| Persistence | PostgreSQL + PostGIS; local SQLite for development | Relational and geospatial records. |
| ORM/migrations | SQLAlchemy 2, Alembic | Persistence and schema evolution. |
| Routing/spatial/optimization | NetworkX, Shapely, OR-Tools | Graph paths, geometry operations and constrained plans. |
| Packaging | Docker Compose | Local reproducible environment. |

### Add only when a use case requires it

| Need | Candidate addition | Guidance |
|---|---|---|
| Earth-observation processing | GDAL, Rasterio, GeoPandas; STAC-compatible catalog client | Pin versions and record processing parameters; use separate workers for large raster jobs. |
| Async jobs and cache | Redis + Celery/RQ or a managed queue | Select one queue pattern; make work idempotent and observable. |
| Object storage | S3-compatible storage or institution-approved equivalent | Keep imagery and reports outside the relational DB; encrypt and apply retention. |
| Map serving | TiTiler/COG or equivalent raster tile service; vector tiles as scale needs grow | Do not add until large layers exceed browser/API limits. |
| ML | PyTorch/ONNX Runtime and task-specific models | Select after dataset and baseline; do not add a generic model just to claim AI. |
| Authentication | Institutional OIDC provider or a maintained auth library | Prefer institution-managed identity for production; demo auth is isolated. |
| Deployment/monitoring | Container registry, reverse proxy, metrics/logging/tracing stack | Fit to campus/cloud policies; avoid storing personal data in telemetry. |

This is a recommendation, not a claim that the repository currently includes these additions. Reuse current dependencies when they meet the requirement; keep the first demo small and deterministic.

## 12. Database entities and relationships

Recommended logical entities; use UUIDs, UTC timestamps, soft deletion where appropriate and PostGIS geometry types with SRID documented. Store large files as object references, not DB blobs.

| Entity | Key fields / purpose |
|---|---|
| `User`, `Role`, `UserRole`, `Session` | Identity, role assignment, account status and revocable sessions. |
| `Incident` | Event type, status, jurisdiction, reported/observed times, summary and validated footprint reference. |
| `Scenario` | Simulation/live mode, seed/template, clock, owner, state and scenario version. |
| `Zone` | Incident/scenario, geometry, severity, label, population estimate, status and provenance. |
| `SourceAsset` | Provider, asset URI, acquisition time, footprint, sensor, resolution, checksum, licence, QA and metadata. |
| `IngestionJob` | Source, status, attempt count, error, timestamps and idempotency key. |
| `Observation` | Candidate finding/report, geometry, observed time, source, confidence, validation state and author/model. |
| `ModelRun` | Model/version, inputs, parameters, runtime, metrics and reproducibility metadata. |
| `DamageFeature` | Building/road/facility candidate, class/severity, geometry, evidence links, confidence and review state. |
| `RoadSegment`, `RoadCondition` | Graph edge, access constraints; time-bound open/restricted/blocked/unknown observations and source. |
| `Facility` | Hospital, shelter, camp, depot or critical infrastructure, geometry, capability, capacity and status. |
| `Resource`, `Inventory` | Team, vehicle, supply, skill, quantity, base location, availability and validity time. |
| `RoutePlan`, `RouteLeg` | Origin/destination, path geometry, cost assumptions, closures, unknown segments, alternatives and freshness. |
| `AllocationPlan`, `Assignment` | Solver inputs/objective, proposed/approved/rejected status, plan version, assigned team/resources and reason. |
| `Approval` | Actor, decision, target/version, reason, timestamp and before/after values. |
| `FieldReport` | Reporter/team, location, category, text/media references, observed time, sync time and validation. |
| `Alert`, `NotificationDelivery` | In-app/external draft, target, approval, provider status, delivery result and idempotency key. |
| `AuditEvent` | Append-only actor/action/object, timestamp, request/trace ID, outcome and integrity metadata. |

Important constraints: geometries have valid SRIDs and spatial indexes; duplicate provider assets are deduplicated by provider ID/checksum; road conditions and resource availability are time-bounded; plan versions reference exact input versions; approvals bind to a specific plan hash/version so edits invalidate approval.

## 13. API outline

Prefix all endpoints with `/api/v1`. Use OpenAPI-generated docs, pagination, typed errors, request IDs and idempotency keys for create/run/notification actions. Enforce role checks on every endpoint.

| Method and route | Purpose / access |
|---|---|
| `GET /health`, `GET /ready`, `GET /capabilities` | Liveness/readiness and configured feature flags; public only where safe. |
| `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /me` | Session lifecycle and current principal. |
| `GET/POST /incidents`, `GET/PATCH /incidents/{id}` | Officers manage incidents; analyst/rescue read scoped subset. |
| `POST /scenarios`, `POST /scenarios/{id}/clone`, `POST /scenarios/{id}/reset`, `POST /scenarios/{id}/advance` | Admin/officer simulation lifecycle; simulation data strictly isolated. |
| `GET/POST /incidents/{id}/zones`, `PATCH /zones/{id}` | Draw/edit zones and set severity; changes are versioned. |
| `POST /assets`, `GET /assets/{id}`, `POST /ingestion-jobs` | Analyst ingestion and asset metadata. Large files use object storage upload flow. |
| `GET /jobs/{id}`, `POST /analysis-runs` | Start permitted processing; inspect status/result. |
| `GET /observations`, `POST /observations/{id}/review` | Review candidate detections; officer validation/rejection with reason. |
| `GET /map/layers`, `GET /map/features` | Layer catalog and filtered vector features; enforce data scope. |
| `GET /roads/conditions`, `POST /roads/conditions` | Read/update road reports with provenance and validity window. |
| `GET/POST /facilities`, `GET/POST /resources` | Manage facilities, camps, teams and inventory with role checks. |
| `POST /route-plans`, `GET /route-plans/{id}` | Generate candidate routes; return alternatives and uncertainty. |
| `POST /allocation-plans`, `GET /allocation-plans/{id}` | Run optimizer and retrieve proposed plan with objective/constraints. |
| `POST /allocation-plans/{id}/approve`, `POST /allocation-plans/{id}/reject` | Officer decision bound to exact plan version and reason. |
| `GET /assignments`, `POST /assignments/{id}/ack`, `POST /assignments/{id}/status` | Rescue team scoped tasks and field updates. |
| `POST /field-reports` | Submit observations/photos/closures; offline sync supported. |
| `GET /alerts`, `POST /alerts/{id}/approve`, `POST /alerts/{id}/deliver` | Review and explicitly authorize configured notification. |
| `GET /audit-events` | Admin/auditor read access; immutable history. |
| `GET /events` (SSE/WebSocket) | Scoped progress and alert updates; never bypasses authorization. |

Return source timestamps, `data_mode`, confidence/quality fields, model/version and trace IDs where relevant. Use `409 Conflict` for stale-plan approval, `422` for invalid geometry/constraints, `429` for provider/rate limits and stable error codes for UI handling.

## 14. Security, privacy and operational safeguards

- TLS in transit; encrypted database, object storage and backups; secrets manager or protected environment configuration.
- Least-privilege RBAC plus jurisdiction and assignment checks; MFA for privileged production roles; short-lived sessions and revocation.
- Validate uploads by MIME/content, size, archive expansion limits and malware scanning; isolate processing workers from public API.
- Escape/sanitize user text, validate GeoJSON geometries and constrain external URL fetches to prevent injection/SSRF.
- Apply rate limits and provider quotas; redact tokens, sensitive coordinates and personal details from logs.
- Keep sensitive personnel, shelter occupancy and vulnerable-person details access-controlled; minimize collection and apply retention/deletion rules approved by the institution.
- Separate simulation and live data at API, database queries, UI labels and notification adapters. Never allow simulated assignments or alerts to reach real integrations.
- Audit log authentication, role changes, data import/export, review decisions, plan edits/approvals, route changes and notification events. Prevent ordinary admin users from rewriting history.
- Back up PostGIS and object metadata; regularly verify restore. Document outage, stale-data and manual fallback procedures.
- Display data license/attribution and source freshness. Prevent terms-incompatible caching or redistribution.
- Pin dependencies, scan images and packages, protect deployment configuration and review security findings before release.

## 15. Implementation phases

| Phase | Work | Exit evidence |
|---|---|---|
| 0. Repository verification | Audit current code against README; map existing screens/endpoints/schema; record implemented/partial/missing; run documented build/check commands. | Capability matrix linked to code/tests; known gaps and baseline demo walkthrough. |
| 1. Core workflow and simulation | Ensure common login/demo identity, four backend roles, scenario CRUD/reset, draw/edit zones, camps/resources, road status and visible simulation labels. | Full offline panel walkthrough; role-denial checks; reset returns known seed state. |
| 2. Routing and allocation | Normalize road graph; route alternatives; closure/unknown handling; OR-Tools allocation proposal; plan versioning and officer approval. | Repeatable route/allocation outputs, constraint report, stale approval invalidation. |
| 3. Data provenance and map layers | Layer registry, six groups, source timestamps/attribution, GeoJSON import/export and cached demo basemap. | Layer toggles, stale-source indicators and attribution visible. |
| 4. Live data adapters | Add one or two permitted sources first; scheduled ingestion, retries/quarantine, health and freshness UI. | Demonstrate successful, failed, stale and duplicate ingest states. |
| 5. Remote-sensing baseline | Select one hazard and available labeled data; build pre/post baseline model; record model runs and validation. | Evaluation report with dataset rights, split protocol, class metrics and limitations. |
| 6. Agent workflow and HITL | Add bounded specialized agents/services, evidence trace, confidence and approval gates. | Traceable recommendation; officer can approve/edit/reject; no action bypass. |
| 7. Advanced research modules | UAV georeferencing/edge inference, multimodal sensor fusion, more hazards and optimized inference as data/team capacity allow. | Separate evaluation per modality/hazard and operational readiness review. |
| 8. Hardening and deployment | Production identity, secrets, backup/restore, logs/metrics, access audit, disaster recovery and user training. | Security review, restore exercise, runbook and release checklist. |

For a student/panel delivery, prioritize Phases 0–3 and a carefully bounded Phase 4 or 5. A polished simulation with one reproducible analysis path is more defensible than claiming a complete live multi-hazard operational system without data and validation.

## 16. Panel demonstration scenario

**Scenario:** “Demo Kalindi Basin Cyclone Response” — fictional, clearly marked simulation using a chosen public basemap and seeded synthetic assets. If retaining the README’s existing flood seed, clone it into a cyclone simulation rather than relabeling real observations.

**Setup:** Define an event footprint around a fictional coastal/riverside region. Add one red high-impact settlement zone, two yellow moderate zones and one green staging zone. Seed three road segments: one open, one restricted and one blocked. Place a rescue camp with two teams/vehicles, a medical camp with finite capacity, a hospital, a shelter and supply inventory. Add a few synthetic reports and pre/post imagery thumbnails or mock analysis features labelled as synthetic.

**Walkthrough:**

1. Sign in as the officer and create the scenario; show the persistent **SIMULATION** banner and scenario clock.
2. Toggle street, satellite, terrain, weather placeholder, hazard, resources and route groups. Draw/edit the affected polygon and assign zone severity.
3. Open a candidate observation and inspect evidence, timestamp, confidence, data source and uncertainty. Reject or amend one intentionally incorrect candidate to demonstrate human oversight.
4. Request routes. Show that the blocked road is excluded, restricted/unknown segments are flagged, and an alternate route is presented with assumptions and ETA range.
5. Run resource allocation. Show zone priority breakdown, team/camp capacity, proposed assignments and any unmet demand.
6. Approve the plan as officer; switch to rescue role and show only assigned task, route, contacts and status controls. Submit a simulated road-closure report.
7. Recompute and show the old plan approval becomes stale; require officer re-approval. Finish with audit timeline and reset scenario.

**Panel message:** The project supports repeatable scenario planning and AI-assisted recommendations. The live monitoring and model-based findings are research modules subject to data availability, validation and human review. No simulated result is a live alert, and no route is certified safe.

## 17. Acceptance criteria

### Product and simulation

- [ ] An authorized user can create, clone, edit and reset a fictional scenario without a live data connection.
- [ ] Rectangle/polygon geometry can be drawn, edited, validated and stored with a documented coordinate reference system.
- [ ] Red/yellow/green zones, rescue camps, medical camps, facilities, resources, teams and road states are visible with clear legends and editable metadata.
- [ ] Every simulation layer, finding, assignment and notification preview is visibly labelled **SIMULATION** and is isolated from live integrations.
- [ ] The walkthrough can be repeated from a known state and yields stable outputs for identical inputs.

### Roles and safeguards

- [ ] Admin, Officer, Rescue Team and Data Analyst share one sign-in entry point and receive only permitted actions/data.
- [ ] API authorization denies prohibited actions even if a user bypasses the UI.
- [ ] Detection review supports approve/edit/reject/request-more-evidence with actor, timestamp and reason.
- [ ] AI cannot dispatch teams, certify road safety or send external alerts; no configured integration can bypass explicit approval.
- [ ] Any change to plan inputs invalidates approval of the previous plan version.

### Maps, data and routing

- [ ] Six map groups can be enabled independently, each with attribution, source and data-age metadata where applicable.
- [ ] Missing, stale or unavailable source data is visible and does not appear as current observation.
- [ ] Routing considers confirmed closures, flags unknown/stale road conditions and returns alternatives or “unreachable.”
- [ ] Route output includes source/graph version, constraints, timestamp, distance and ETA assumptions; UI says route guidance is not a safety certification.
- [ ] Allocation respects team skills/capacity, camp inventory/capacity and declared priorities; infeasibility and unmet demand are explained.

### Research and operations

- [ ] Each remote-sensing output links to source asset, timestamp, processing/model version, confidence and QA/provenance metadata.
- [ ] Model evaluation is documented on a held-out event/geography/time split with task-appropriate metrics, limitations and failure cases.
- [ ] Agent workflow is bounded, logged, reproducible and interruptible at human approval gates.
- [ ] Health/readiness reports distinguish API, database, workers and provider status; job failures are observable and retryable.
- [ ] Backups can be restored; secrets are not stored in source; sensitive data is role-scoped and retention is documented.

## 18. Reference links and assumptions

- [Disaster-ResQ-AI public repository and README](https://github.com/Thanooz45/Disaster-ResQ-AI) — README states the present scope, architecture choices, demo configuration and decision-support boundary. Code-level status remains to be checked locally.
- [Official RESPOND Basket 2026 PDF](https://www.isro.gov.in/media_isro/pdf/Respond_Basket_2026.pdf) — see NRSC topic `RES-NRSC-2026-002`, printed pages 99–100 (PDF pages approximately 123–124).
- [ISRO Supported Areas of Research / RESPOND Basket information](https://www.isro.gov.in/ISRO_EN/SupportedAreasofResearch.html) — official programme and submission information.

**Assumptions to revisit during Phase 0:** the existing repository remains the source of truth; the README’s stack and safeguards still describe the current branch; a student demonstration can use synthetic or appropriately licensed public data; external services and credentials may be unavailable; and all live operational use requires institutional authorization, data agreements, validation and trained human operators.
