# Disaster-ResQ-AI: Repository Audit and Incremental Integration Plan

**Audit basis:** public repository `Thanooz45/Disaster-ResQ-AI`, branch `main`, inspected on 7 December 2026. The checkout inspected for this plan is `work/Disaster-ResQ-AI`. This is a code and documentation review; the application was not run and tests were not executed. Findings below distinguish code inspection from README/specification claims.

## Executive summary

This is not an empty starter project. The repository already contains a substantial flood-focused decision-support workflow in a React/Leaflet frontend and a FastAPI modular monolith backed by SQLAlchemy, Alembic, and PostGIS (SQLite is supported for local development). It has event and evidence intake, analysis job records, proposed affected polygons and analyst review, impact/risk/priority calculation, resource planning, response team proposals, route recommendations, alerts with approval gates, audit records, and operating documentation.

The best next step is incremental integration around a single versioned incident data flow: preserve the existing APIs and tables, add explicit provenance/version links between evidence, observations, model runs, reviews, and downstream plans, and make live data acquisition a separately governed and observable subsystem. Keep demo/simulation data isolated and unmistakably labelled. Keep model outputs advisory until reviewed. Keep dispatch and public alert delivery behind explicit human approvals.

The repository does **not** establish government, NASA, or ISRO certification, endorsement, operational adoption, or partnerships. References to “NRSC/ISRO-aligned” in code are naming/description, not evidence of institutional affiliation or validation.

## Evidence labels

- **Code-verified:** visible in source files and wiring; this does not imply that a deployment or external provider was exercised.
- **README/docs claim:** stated in repository documentation or the embedded specification pack; it may be consistent with source but is not runtime verification.
- **Recommendation:** proposed future work, not a claim about current behavior.
- **Not runtime-verified:** not tested by starting services, calling external providers, or running the test suites for this audit.

## Repository map and current architecture

```mermaid
flowchart LR
  subgraph UI[web: React + TypeScript + Leaflet]
    Pages[Events / Evidence / Map / Analysis / Priority / Planning / Coordination / Alerts / Audit]
    Client[web/src/api/client.ts]
    Pages --> Client
  end
  Client --> API[FastAPI /api/v1]
  subgraph API
    Auth[JWT + role dependencies]
    Routes[events, evidence, analysis, impact_priority, planning, coordination, alerts, system]
    Services[geospatial / scoring / optimisation / coordination / alerts / assistant / audit]
    Adapters[weather / routing / notifications]
    ML[segmentation / risk / damage interfaces]
    Jobs[FastAPI BackgroundTasks + DB job records]
    Routes --> Auth
    Routes --> Services
    Routes --> Jobs
    Services --> Adapters
    Services --> ML
  end
  API --> DB[(SQLAlchemy models; Alembic; PostGIS or local SQLite)]
  Jobs --> DB
  Adapters -. configured external calls .-> Providers[Open-Meteo / OSRM / map tiles / Overpass / optional LLM]
  Files[(UPLOAD_DIR)] --> API
```

**Code-verified integration points:** `api/app/main.py` constructs FastAPI, CORS, request-ID middleware, exception handlers, and routers. `api/app/api/v1/router.py` mounts versioned endpoint modules. Endpoint modules depend on `core/security.py`, `db/session.py`, and services. Persistence is centralized in `db/models.py` and `db/migrations/versions/`; spatial values pass through `db/types.py`. The browser API client is `web/src/api/client.ts`; map rendering is concentrated in `web/src/components/EventMap.tsx`; workflow views live in `web/src/pages/`.

### Existing data flow

1. An analyst/coordinator creates an `Event` with an AOI and source/data-mode metadata.
2. Evidence files are validated and checksummed, stored under `UPLOAD_DIR`, and represented by `EvidenceAsset`; reference layers are stored as geometries/properties.
3. An analysis job references evidence IDs. The runner calls segmentation/damage interfaces and persists candidate `AffectedArea`/`DamageObservation` records.
4. Analysts review proposed areas/observations; accepted or edited areas feed impact, risk, and priority services.
5. Coordinators create resource demands, run optimization, inspect scenarios, and save a plan (which affects inventory reservation).
6. Coordinators create tasks and team-assignment proposals. Approvers decide on proposals. Route recommendations can be created and separately verified by a coordinator/approver.
7. Coordinators draft alerts; approvers approve and explicitly confirm sending. Default mock delivery writes an in-app delivery record.
8. Consequential actions are recorded in `AuditLog`; the assistant summarizes persisted incident facts and suggested next steps.

## Feature inventory

| Capability | Status from code inspection | Evidence / gap |
|---|---|---|
| Event lifecycle and provenance | Implemented | `events.py`, `Event`; event carries hazard, AOI, status, timestamps, freshness, source, data mode, version. Hazard constraint currently allows only `flood`. |
| Evidence intake | Implemented with bounded validation | `evidence.py`, `EvidenceAsset`, `validate_upload_bytes`: extension/MIME/size/signature or JSON parse, checksum, filename sanitization. Review archive/quarantine/virus scanning and raster metadata normalization are not shown. |
| GIS map | Partially implemented | Leaflet AOI, affected areas, risk, facilities, roads, team/routes, satellite and OSM tile choices, table alternative. Reference-layer enum includes population/admin types, but map code visibly renders only selected kinds; no complete population/admin/time-slider workflow is verified. Public tile and Overpass calls are dependencies. |
| Flood/damage remote sensing | Interface and demo/unavailable paths implemented; operational models missing by default | `ml/segmentation.py`, `ml/damage.py`, analysis runner, model registry/evaluation tables. Docs explicitly say no trained flood weights ship and damage model is not configured. Image upload alone is not evidence of calibrated SAR/optical inference. |
| Async analysis execution | Partially implemented | Persisted job lifecycle and cancellation endpoint; execution is FastAPI `BackgroundTasks` or explicit sync option, not a durable distributed queue. A process crash/redeploy can interrupt in-flight work. |
| Exposure, risk, priority | Implemented baseline | Geospatial intersection, deterministic `risk-baseline-v1`, explainable `priority-v1`, unknown-component handling, override endpoint. Quality depends on the supplied layer data and spatial coverage. |
| Cost/resource planning | Implemented, approximate | OR-Tools CBC and greedy fallback, scenario comparisons, saved plan. Code/docs state transport uses geodesic straight-line cost and excludes road/vehicle constraints. |
| Team proposals and routes | Implemented decision support | Capability/freshness-aware proposal endpoints and approvals; NetworkX/OSRM adapter options, closure observations, route caveats and verification endpoint. A route suggestion is not a safety assessment. |
| Alert lifecycle | Implemented with mock default | Draft/approval/explicit confirmation/idempotency flow and mock outbox. Provider delivery and operational communications governance are not established by source alone. |
| Weather/live monitoring | Limited | Open-Meteo adapter and demo fixture exist; alert page has periodic refresh. No general durable ingestion/sensor platform, source health dashboard, or broad provider registry is evidenced. |
| Agentic AI | Partially implemented; label exceeds mechanism | `services/assistant.py` builds four deterministic role-labelled summaries from database facts and may ask an optional LLM to rewrite the summary. No independent agents/tools/planning loop are evidenced. Assistant endpoint is duplicated in `api/app/api/v1/system.py`. |
| Authentication/RBAC/audit | Implemented baseline | JWT, server-side role dependencies, five roles, redaction helper, append-oriented audit writes. Rate limiter is process-local; production identity federation, MFA, authorization policy testing depth, and immutable external audit retention are not established. |
| Tests/operations docs | Present in repository, execution unverified | API tests, frontend Vitest setup, smoke script, migrations, backup scripts and runbooks exist. README documents pytest/build commands, but this audit did not run them. |

## Implemented, partial, broken, and missing summary

### Implemented (source paths exist and are wired)

- Event and reference-layer APIs, evidence upload and content routes, analysis jobs, area review, impact/risk/priority APIs, inventory/demand/optimization, team/task/assignment/route APIs, alert/observation APIs, audit/model/assistant APIs.
- Five role names: `viewer`, `analyst`, `coordinator`, `approver`, `admin`. Mutating API handlers apply role dependencies; read scopes vary by endpoint.
- GIS geometry storage abstraction with PostGIS types and SQLite support; migrations through M0/M1/M2/Phase 2 schemas.
- Human review for proposed areas and approval/verification steps for team assignments, routes, and alerts.

### Partially working or constrained

- Remote sensing has callable interfaces and demo fixtures but no bundled production weights or demonstrated validation. Capability checks based on a configured file path do not by themselves prove model evaluation or suitability.
- Job state is persisted, but execution uses in-process FastAPI background tasks (and supports sync execution). This is suitable for a controlled demo, not robust long-running distributed processing.
- “Live” means different things by component: weather can call Open-Meteo, routing can call OSRM, map layers can use public tiles, and Overpass can fetch buildings. These are independent public-service integrations with different freshness, licensing, availability, privacy, and rate-limit considerations. They are not a unified operational live feed.
- Planning is an allocation/cost model, not a road-network vehicle-routing optimizer. Allocation output is not automatically dispatch.
- Assistant outputs are grounded in saved database facts, but the four “agents” are deterministic sections; an optional external LLM can narratively refine the result. The LLM integration is not a tool-using or autonomous agent framework.
- Spatial layer types currently enumerate population grid, administrative boundary, critical facility, and road network; the map’s coverage and data-ingestion contracts need completion for all intended layers.

### Code defects / audit flags

- **Code-verified duplication:** `system.py` defines `AssistantQueryRequest` and the same `POST /events/{event_id}/assistant` operation twice. The second definition shadows the Python symbol and FastAPI may register duplicate operations. Remove the duplicate and keep a single route.
- **Code-verified scalability limit:** `SlidingWindowRateLimiter` stores buckets in process memory; multiple workers do not share limits and counters disappear on restart. Keep it for development or replace with shared infrastructure before multi-worker deployment.
- **Code-verified execution limit:** analysis job processing is not backed by a durable queue. Add a transactional outbox/queue dispatch mechanism before relying on long-running raster work.
- **Configuration review:** `.env.example` and production compose must be compared against deployed secret handling and public-service configuration before an operational deployment. The sample Docker Compose exposes development services and sample credentials; this is for local use.
- **Not runtime-verified:** whether the duplicate route causes an OpenAPI warning or concrete runtime behavior; whether migrations apply cleanly on target DBs; whether all UI workflows work end-to-end; external-provider uptime, terms, and current availability.

### Missing capabilities for the stated high-assurance ambition

Recommendations, not current-state claims: multi-hazard/event taxonomy; durable ingest and processing queues; explicit live/simulation environments and replay; end-to-end lineage and reproducibility; provider licensing and SLA inventory; operational identity federation/MFA; fine-grained tenant/incident authorization; deployment hardening/observability/SLOs; evaluated, geographically representative remote-sensing models; calibrated uncertainty; data-quality and drift monitoring; offline/low-bandwidth workflows; signed/immutable audit exports; formal exercises and independent validation. These are engineering and governance work, not claims that adding features establishes government or space-agency readiness.

## Target end-to-end architecture

Preserve the modular monolith and existing domain modules. Introduce clearer seams before considering service decomposition:

```mermaid
flowchart TD
  Operator[Operators: viewer / analyst / coordinator / approver / admin] --> UI[React workspace]
  UI --> API[Versioned FastAPI API]
  API --> Policy[AuthN, RBAC, incident scope, validation, rate limits, request ID]
  Policy --> Domain[Domain services: event, evidence, GIS, impact, planning, coordination, alerts]
  Domain --> DB[(Postgres + PostGIS)]
  Domain --> Outbox[(Transactional outbox)]
  Outbox --> Queue[Durable worker queue]
  Queue --> Workers[Ingest / raster preprocessing / inference / GIS / notifications]
  Workers --> Object[(Object storage: immutable source assets + derived artifacts)]
  Workers --> DB
  Providers[Weather / gauges / EO catalogs / imagery / road graph] --> Ingest[Provider adapters + schema validation]
  Ingest --> Object
  Ingest --> DB
  Domain --> Review[Human review gates]
  Review --> Domain
  Domain --> Plans[Versioned decision snapshots and proposals]
  Plans --> Approvals[Explicit approval and confirmation]
  Approvals --> Outbox
  DB --> Audit[Append-only audit + lineage]
  Simulation[Isolated replay/simulation namespace] --> Ingest
```

**Incremental boundary:** Keep existing `api/app/api/v1`, `services`, `adapters`, `ml`, and ORM structure. Add `ingestion/`, `workers/`, and `domain/provenance` only when first use cases are scoped. Keep API calls and persisted records backward compatible; additive optional fields first, then versioned contracts where needed.

## Recommended integration changes

### 1. Establish source-to-decision lineage

Add a reusable provenance record or normalized fields across existing records: `source_id`, `source_record_id`, `observed_at`, `received_at`, `valid_from/valid_to`, `license`, `spatial_resolution`, `processing_version`, `input_snapshot_hash`, and `supersedes_id`. Link outputs to exact evidence/reference-layer versions and model registry/evaluation records. Existing hashes and timestamps are a useful base; avoid replacing them. Store large rasters and derived artifacts in object storage, keeping metadata/checksum/URI in PostGIS.

### 2. Separate monitoring from simulation

- Live monitoring: provider adapter with explicit credentials/config, polling schedule, last-success/last-error, freshness threshold, source attribution, retry/backoff, idempotent ingestion, and alert-on-feed-staleness. Do not imply that UI polling itself performs ingestion.
- Manual simulation/replay: separate namespace or `scenario_id`, deterministic clock, seed and fixture manifest, imported event timeline, and replay controls. Enforce `data_mode=demo/simulation` through persistence and API responses; do not allow simulation records to enter operational approval or outbound alert flows without an explicit controlled promotion step.
- Keep the existing demo scenario and current demo labels. Add an environment/data-mode badge that cannot be hidden on maps, exports, and alert drafts.

### 3. Make the remote-sensing pipeline explicit

Use the existing evidence API, `EvidenceAsset`, `AnalysisJob`, `ModelRegistry`, `ModelEvaluation`, `AffectedArea`, and review APIs as integration points:

1. Register imagery scene metadata and license; validate CRS, timestamps, bands, nodata, footprint, dimensions, and checksum.
2. Stage source file in object storage; produce immutable preprocessing manifest (sensor/product, reprojection, cloud/no-data mask, tile grid, normalization, code/container version).
3. Enqueue a durable analysis job; worker performs segmentation/damage inference and writes a derived artifact plus per-feature confidence/uncertainty and exact input/model lineage.
4. Check model evaluation/geographic applicability and reject unavailable/mismatched model configurations. Track evaluation report and version in `ModelRegistry`/`ModelEvaluation`.
5. Save outputs as proposed; require analyst acceptance/edit/rejection before exposure/priority/planning uses them. Preserve original outputs and reviewer identity/reason.

No NASA/ISRO/NMDA/other feed should be named a partner or presumed accessible. Integrate a source only after its actual public interface, license, attribution, auth, rate limits, and data quality are verified.

### 4. Constrain AI assistant and approval flow

Retain the current deterministic assistant as a helpful summary. Label its four sections as generated summaries, not autonomous agents. For a future tool-using system, expose only read-only, allowlisted tools initially; cite record IDs and timestamps for every factual claim; validate outputs against typed schemas; prevent the model from mutating decisions, approving, dispatching, or sending alerts. Persist prompt/model/version, retrieved-record IDs, output hash, and human disposition. Require analyst/coordinator review before any recommendation enters a plan. LLM providers remain optional and capability states should reflect configured+validated status, not just key/path presence.

### 5. Improve routing and resource optimization

Keep OR-Tools and the transparent greedy fallback. Add road-network travel time/capacity only after a versioned, licensed, timestamped road graph is available. Separate supply allocation from vehicle routing. Version objective/constraints and input snapshot; report infeasible/unmet demand, assumptions, freshness, and sensitivity. Make route candidates include source, graph version, closure time, alternative path, uncertainty, and reviewer verification. Never display a calculated route as cleared or safe. Approval records continue to express human intent, not dispatch.

### 6. Finish the GIS layer model

Preserve existing `ReferenceLayer` and add layer catalog metadata with data owner/source, license, geometry/raster URI, CRS, resolution, valid time, update cadence, freshness, scale limits, and access policy. Complete and distinguish: event AOI; proposed/accepted flood extent; hazard depth/severity; population grid; admin boundaries; critical facilities/shelters/hospitals; roads/bridges; closures/observations; team locations/routes; satellite basemap; derived damage. Add temporal filtering and accessible equivalent feature list/table. Use controlled basemap/proxy/cache configuration for deployments; don’t make critical features depend on a public tile server.

## API, database, middleware, roles

### API changes (additive and versioned)

- Add source/provider status endpoints and event-scoped layer catalog/filtering; add ingestion runs and explicit replay/simulation endpoints in a later API version or as additive `/api/v1` paths.
- Extend analysis jobs with `input_manifest_id`, `queue_id`, `attempt`, `heartbeat_at`, `cancel_requested_at`, `progress_detail`, `result_manifest_id`, and structured failure/retry fields.
- Extend all generated decision records with provenance/input version and `review_state`; provide comparison endpoints for model/run/plan revisions.
- Add idempotency keys for ingest and all consequential write endpoints, not only alert send; require optimistic version/ETag on inventory updates as well as existing event/approval flows.
- Use consistent pagination for audit, alerts, observations, jobs, layers, and history; currently some endpoints return `next_cursor: null` and fixed lists.
- Add `scenario_id`/environment scope to simulation data while preserving existing `data_mode` values for compatibility.

### Database and migration approach

- Continue Alembic migrations; add a new migration per schema increment, no table drops/renames in the first stage.
- Candidate additive tables: `ingestion_sources`, `ingestion_runs`, `source_records` (or normalized provenance), `artifact_manifests`, `scenario_replays`, `outbox_messages`, and `approval_decisions` if current audit/decision records prove insufficient.
- Add indexes for event+observed time, source+received time, job state+created time, and spatial columns where actual query patterns justify them. Retain EPSG:4326 API/storage contract unless a measured spatial-processing need justifies a documented projected working CRS.
- Backfill new provenance fields as `unknown`/null; never invent historical metadata. Verify row counts/checksums and keep backup/restore steps before any production migration.

### Middleware and cross-cutting controls

Current middleware includes CORS and request-ID attachment; exception handling is registered centrally. Recommended additions: trusted-proxy aware client IP handling; shared Redis/database-backed rate limiting; structured access/security logs with redaction; request size/time limits; CSRF protection if auth moves to cookies; content security policy and security headers at proxy; tenant/event scope authorization; trace/metrics propagation; upload quarantine/scanning; durable queue visibility. Keep middleware thin; domain rules belong in services/dependencies.

### Role matrix (retain roles; tighten per endpoint)

| Role | Intended permissions |
|---|---|
| viewer | Read event/map/approved summaries; no contact references or operational writes. |
| analyst | Upload/register evidence, run analysis, review model outputs, compute impact/risk/priority. No approve/send authority. |
| coordinator | Manage events, reference layers, inventory/demand/plans, teams/tasks, proposals/routes, and draft alerts; cannot approve own consequential proposal where separation-of-duties policy applies. |
| approver | Approve/decline assignment and alert decisions, verify routes, explicit send confirmation; all decisions reasoned and audited. |
| admin | User/configuration/platform administration; sensitive data access should remain audited and narrowly scoped. |

Implement incident/event-level scopes and separation of duties rather than relying on role name alone. Review whether endpoint visibility should be narrowed for `viewer` and `analyst`; ensure audit and assistant routes enforce event scope and approved data visibility.

## Security, reliability, and verification

- Production identity: OIDC/SAML-compatible identity provider, MFA, managed signing keys/rotation, short-lived sessions, disable demo auth; add revocation/session versioning.
- Least privilege for DB, object storage, workers, and provider credentials. Use a secret manager and TLS; remove development defaults from production configuration.
- Upload safety: inspect actual raster content, decompression/resource limits, malware scanning/quarantine, checksum verification after storage, and signed short-lived download access.
- Durable operations: queue retries with dead-letter handling, job leases/heartbeats, cancellation semantics, backpressure, database/object-store backup consistency, restore drills, provider timeouts/circuit breakers.
- Observability: correlation/request IDs, worker/job IDs, provider latency/error/freshness metrics, queue age, ingest lag, audit export and retention. Do not log raw contact references or tokens.
- Decision assurance: model evaluation split by geography/time, calibration, confidence intervals, false-negative analysis, drift checks, independent analyst review, and visible limitations. No performance or certification claims without evidence.

### Verification plan for implementation phases

Run the repository’s current backend suite (`api/.venv/bin/pytest -v` per README) and frontend build (`web/npm run build`) before and after each change, plus targeted API/DB contract tests. Extend tests for duplicate OpenAPI operation absence, job recovery/retry, idempotent ingest, provenance completeness, replay isolation, role/event scope, concurrency on inventory/approvals, provider freshness/degradation, model review required before downstream scoring, and route caveats. Add PostGIS integration, migration upgrade/downgrade, restore rehearsal, and accessible map/table checks. These are recommendations; none were run during this audit.

## Phased implementation and acceptance criteria

| Phase | Scope and precise integration points | Acceptance criteria |
|---|---|---|
| 0. Stabilize (small) | Remove duplicate assistant declaration/route in `api/app/api/v1/system.py`; document audit. Confirm OpenAPI has one assistant operation. | One handler remains; operation ID/path unique; assistant result unchanged. |
| 1. Baseline contracts | `core/provenance.py`, `db/models.py`, `schemas.py`, API serializers, `web/src/api/client.ts`; define common provenance and scenario semantics. | Existing records still load; new writes record source/time/mode; missing historical values remain explicitly unknown; API client compiles. |
| 2. Safe data intake | `evidence.py`, `EvidenceAsset`, adapters, object storage boundary; provider registry and ingestion run records. | Re-ingest is idempotent; source license/time/coverage captured; failure and staleness visible; no simulation/live ambiguity. |
| 3. Durable analysis | `analysis.py`, `jobs/runner.py`, `AnalysisJob`; transactional outbox plus worker; artifact manifests. | Restart/retry does not lose job; duplicate enqueue safe; source/model/preprocessing lineage complete; output remains proposed pending analyst review. |
| 4. GIS and monitoring | `ReferenceLayer`, `EventMap.tsx`, `EventWorkspacePage.tsx`, alerts observations; full catalog and temporal/freshness UI. | Intended layers render from source metadata; accessible table has same key facts; stale/missing feeds clearly degrade; simulation replay separated. |
| 5. Planning/coordination | `optimisation.py`, `planning.py`, `coordination.py`, route adapters; version road graph and separate allocation from vehicle routing. | Plans reproducible by input hash; stale closure surfaced; alternatives/unmet demand explained; no dispatch occurs; human approvals audited. |
| 6. AI governance | `assistant.py`, `system.py`, model registry/evaluation, UI assistant panel. | Facts cite stored records; generated narrative is labeled; tool access is read-only; model/config not evaluated is unavailable; no approval/dispatch/send tool exists. |
| 7. Production assurance | `core/security.py`, middleware in `main.py`, deployment compose, docs, monitoring/backups. | Shared rate limits, identity/MFA integration, secrets/TLS/least privilege, restore drill, alerts on queue/feed health, security review and operational exercises complete. |

Do not attempt to implement all phases as a single rewrite. Each phase should ship with an additive migration, compatibility review, rollback note, and operator-visible acceptance evidence.

## Small first improvement made

After documenting the audit and plan, the duplicate assistant request schema and endpoint block in `api/app/api/v1/system.py` was removed, leaving the first existing handler and response behavior intact. This is a local source edit only; no remote branch was changed. The project’s tests/build were not run for this audit, so runtime/OpenAPI behavior remains to be verified using the Phase 0 acceptance check above.

## Source files reviewed

- `README.md`; `docs/ARCHITECTURE_DECISIONS.md`; `docs/SECURITY_AND_PROVENANCE.md`; `docs/DEPLOYMENT_AND_OPERATIONS.md`; `docs/LOCAL_RUN_GUIDE.md`.
- `SDP_Antigravity_Spec_Pack/SDP_MASTER_SPECIFICATION.md`, `DATA_AND_API_CONTRACTS.md`, `FLOWCHARTS.md`, `MILESTONES_AND_ACCEPTANCE.md` (treated as specifications, not proof of runtime behavior).
- `api/app/main.py`, `api/app/api/v1/*.py`, `api/app/core/{config,security,capabilities,provenance}.py`, `api/app/db/{models,types,session}.py`, migrations, services, adapters, ML interfaces, and job runner.
- `web/src/api/client.ts`, `web/src/components/EventMap.tsx`, `web/src/pages/*.tsx`, `docker-compose.yml`, `infra/compose.prod.yml`, and repository tests (read only).
