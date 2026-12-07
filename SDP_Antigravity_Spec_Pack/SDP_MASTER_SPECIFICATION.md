# SDP — Disaster Intelligence, Cost Optimisation and Emergency Response

**Implementation handoff for Antigravity**  
Version 1.0 · 6 December 2026 · Status: build specification

## 1. Product definition

Build a web application that helps a human disaster-response coordinator turn disaster evidence into a traceable situation picture and a resource plan. The system covers two phases:

- **Phase 1 — Intelligence and cost optimisation:** ingest or upload evidence; map an event and affected areas; estimate exposure and risk; calculate transparent priority scores; compare resource plans and costs.
- **Phase 2 — Response coordination:** maintain teams and resources; suggest team allocations and safe routes; prepare alerts; track acknowledgements and updates.

The system is decision support. It must never claim to autonomously dispatch emergency services, certify a route as safe, or send public alerts without explicit human approval and an enabled integration. Every forecast, detection, estimate and recommendation must show its source, timestamp, uncertainty/limitations, and whether it is demo or operational data.

### Goals

1. Deliver a usable flood-focused MVP with a seeded demonstration scenario.
2. Keep all model outputs reviewable, overrideable, and linked to inputs and model versions.
3. Make Phase 1 useful without live data feeds or trained models.
4. Add Phase 2 as recommendations and human-confirmed coordination, not autonomous dispatch.
5. Provide a clean path to real data and production services through adapters, configuration, and audit logs.

### Out of scope

- Guaranteed prediction of a disaster or casualty counts.
- Autonomous dispatch, evacuation orders, or public-warning publication.
- Medical triage or individual-level personal risk decisions.
- Unverified live feeds, fabricated model performance, or invented data provenance.
- Multi-hazard operational coverage in MVP. Flood is the first hazard; other hazards are future extensions.

## 2. Users and permissions

Roles: `viewer` (read dashboards), `analyst` (create events, import evidence, review model results), `coordinator` (edit plans, teams and resource assignments; propose alerts), `approver` (approve/reject assignments and alert drafts), `admin` (users, configuration, integrations). Enforce permissions on the API, not only in the UI. For the demo, provide seeded users or a documented local demo login; never hardcode production credentials.

## 3. Status and provenance rules

Every record or output that can influence a decision has `data_mode`: `demo`, `uploaded`, `external`, or `operational`; `source_name`; `observed_at`; `received_at`; and a freshness status (`current`, `stale`, `unknown`). The UI must visibly label demo/synthetic records. Synthetic records must be geographically plausible but explicitly fictional. Missing/old data must not silently become zero or be represented as current. A model without verified weights/training data must return `unavailable` or a clearly labelled baseline; never simulate AI confidence as if it were validated.

## 4. Architecture and stack

### Required stack

- Frontend: React, Vite, JavaScript or TypeScript (prefer TypeScript), plain CSS, React Router, Leaflet with OpenStreetMap-compatible tile configuration.
- API: Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, Uvicorn.
- Persistence: PostgreSQL + PostGIS; use GeoJSON at API boundaries, SRID 4326 for stored coordinates. Redis/Celery is optional only if asynchronous jobs require it; MVP may use a database-backed job/status abstraction and FastAPI background tasks.
- ML: PyTorch for flood segmentation (U-Net baseline); optional damage detection only after suitable labelled data. XGBoost and/or LSTM risk model only when time-series data and evaluation support it. OpenCV/Rasterio for imagery where installed.
- Optimisation: OR-Tools for constrained resource allocation; NetworkX for graph-based route suggestions. The first MVP can use a deterministic transparent baseline if these are not warranted yet.
- Orchestration: LangGraph is optional for a genuinely multi-step, stateful workflow. Do not add an LLM or LangGraph to deterministic CRUD, scoring, inference, or optimisation. Any generated narrative must be grounded in saved facts and labelled as generated.
- Packaging: Docker Compose for local development; production deployment provider is configurable and documented.

### Service layout

Use a modular monolith initially. Keep boundaries clear without premature microservices:

```text
web/                 React UI
api/app/api/v1/      routers and request/response schemas
api/app/core/        settings, security, logging, errors
api/app/db/          models, session, migrations, seed
api/app/services/    event, geospatial, assessment, scoring, planning
api/app/adapters/    weather, imagery, notifications, routing
api/app/ml/          model registry, preprocessing, inference, evaluation
api/app/jobs/        asynchronous job interfaces and workers
api/tests/           unit, API, integration tests
docs/                specification and operator notes
infra/               Docker, deployment, backup examples
```

Keep API routers thin. Put domain rules in services. Integrations must be replaceable adapters; no vendor credentials in source. Use `.env.example` with safe placeholders.

### Data flow

1. User creates an event or imports/upload evidence.
2. API validates metadata, stores original file in configured object storage or a local development volume, and saves a provenance record.
3. An analysis job references immutable evidence IDs and a versioned model/configuration.
4. Results are persisted with status, geometry, score, model/version, inputs, timestamps, and limitations.
5. Deterministic exposure and priority calculations combine result layers and reference data.
6. Optimizer produces one or more proposals with objective, constraints, cost assumptions, and unmet demand.
7. Coordinator reviews, edits, and saves a plan; approver confirms it. Only then may a configured integration send an alert, and only after a separate explicit confirmation.

## 5. Functional requirements

### Phase 1 — required MVP

**P1. Events and evidence**
- Create, view, edit, archive an event with name, hazard (`flood` initially), status, area of interest, start/observed time, description, owner, and provenance.
- Upload GeoJSON and supported raster/image inputs with type/size validation; store metadata, checksum, and storage URI. Unsupported input gets a clear error. Demo scenario must work without uploads.
- Import reference features (population grid/administrative boundaries/roads/critical sites) via documented sample files; preserve source/date/licence metadata.

**P2. Detection and affected-area mapping**
- Run a model job against compatible imagery. MVP ships a model interface plus a clearly labelled demo result; only enable U-Net inference when compatible trained weights and class metadata are supplied.
- Return polygon/mask geometry or raster reference, class, pixel/area statistics, model version, confidence (only if calibrated/meaningful), processing status, and caveats.
- Analyst can accept, reject, or edit a proposed affected boundary. Preserve original model output and edits as separate versions.

**P3. Exposure and impact**
- Intersect affected geometry with population/reference layers and critical facilities using PostGIS.
- Return estimated exposed population and counts by facility category, with source date, spatial resolution, and method. Mark estimates as approximate; do not infer individual harm.
- Damage detection is optional: expose a capability state (`not_configured`, `demo`, `available`) and do not imply building damage labels unless a trained, evaluated model exists.

**P4. Risk and priority**
- Provide a baseline risk layer from supplied inputs or clearly marked demo data. Support XGBoost/LSTM behind a model interface only when a temporal dataset, held-out evaluation, and monitoring are present.
- Store risk as a time-bounded estimate with horizon, location, score/category, factors, model or baseline version, input timestamps, and limitations.
- Priority score is configurable and explainable. Default normalized 0–100: 35% estimated exposed population, 30% severity, 20% critical-facility exposure, 15% access/isolation. Each component may be `unknown`; renormalize over known components and display the available-data coverage. No valid components means `unscored`, not zero. Coordinator can inspect and override rank with reason; save both computed and overridden values.

**P5. Cost optimisation**
- User defines resource types, available quantities, unit costs, depot locations, demand assumptions, capacity, and budget.
- Solve a capacitated allocation problem minimizing estimated supply + transport cost, with priority-weighted unmet demand penalty and optional budget constraint.
- Results include allocation by depot/area/resource, unmet demand, estimated cost breakdown, assumptions, objective status, constraints, and solver/version. If infeasible, explain which demand or constraint is unmet; never claim “optimal” unless solver reports an optimal solution. MVP may use a deterministic greedy baseline and label it as such.
- Allow scenario comparison (baseline vs edited inputs) and save a reviewed plan.

### Phase 2 — response coordination

**P6. Team and resource registry**
- CRUD for team/unit, capability tags, capacity, status, home/base location, last location and timestamp, contact channel (restricted), and availability windows.
- Resource inventory by type, quantity, location, reserved/available quantity, unit/cost; record movements and assignments transactionally.

**P7. Allocation and routing**
- Suggest team-to-area assignments constrained by capability, availability, capacity, and time window. Show unmet tasks and why a team was excluded.
- Route suggestions use a configurable routing provider or a graph built from road data. Incorporate reported closures only when timestamped. Display route source/time, distance, estimated travel time if available, and uncertainty. A route is a suggestion; require human verification and approval.
- Do not create a route if road/access data are absent; explain fallback. Never assert route safety.

**P8. Alerts and live monitoring**
- Draft alerts from reviewed event facts with audience, channel, language, source facts, expiration, and approval state. Phase 2 demo uses an in-app outbox/mock provider. Live SMS/email/public integrations are disabled until configured and explicitly approved.
- Every send requires authorized human confirmation. Keep message body, recipient/audience, approver, timestamp, provider result, and idempotency key in an audit log. Support cancel/withdraw/update workflow where provider permits.
- Update event, observations, team status, and assignment progress; refresh UI by polling initially. WebSocket/SSE is optional later. Display `last_updated_at` and stale/offline state.

## 6. Workflows and flowcharts

Detailed easy-to-read diagrams live in [FLOWCHARTS.md](FLOWCHARTS.md). Implement and demonstrate at minimum: event/evidence intake; analysis; exposure/priority; cost plan; Phase 2 allocation/route proposal; alert approval; and the end-to-end project flow.

## 7. Database design

Use UUID primary keys, UTC `timestamptz`, created/updated timestamps, soft archive where appropriate, foreign keys, check constraints, and indexes. Use `geometry(Geometry,4326)` or typed geometry columns with GiST indexes. JSONB only for variable provenance/configuration, not core queryable fields.

Core tables (full fields and example payloads: [DATA_AND_API_CONTRACTS.md](DATA_AND_API_CONTRACTS.md)):

- `users`, `roles`, `user_roles`
- `events`, `evidence_assets`, `data_sources`, `reference_layers`
- `analysis_jobs`, `affected_areas`, `damage_observations`, `risk_estimates`
- `impact_assessments`, `priority_assessments`, `priority_overrides`
- `resource_types`, `depots`, `inventory`, `demands`, `optimisation_runs`, `allocations`
- Phase 2: `response_teams`, `team_locations`, `tasks`, `team_assignments`, `route_recommendations`, `alerts`, `alert_deliveries`, `observations`
- `audit_log`, `model_registry`, `model_evaluations`

Protect personal/contact data with least privilege and retention controls. Avoid personal data in demo fixtures. Use immutable audit entries for approvals, overrides, plan changes and alert actions. Use transactions for inventory reservation and approval state transitions.

## 8. API conventions

Base path `/api/v1`; JSON; GeoJSON geometry; ISO-8601 UTC datetimes; UUIDs; OpenAPI generated by FastAPI. Use cursor or page pagination consistently. Return standard errors `{ "error": { "code", "message", "details", "request_id" } }`. Require authentication except health/readiness and an explicitly enabled local demo mode. Use role checks and idempotency keys on mutating approval/send actions. See [DATA_AND_API_CONTRACTS.md](DATA_AND_API_CONTRACTS.md) for minimum routes and concrete JSON contracts.

Minimum route groups: `/auth`, `/events`, `/evidence`, `/analysis-jobs`, `/affected-areas`, `/impact-assessments`, `/risk-estimates`, `/priorities`, `/resources`, `/optimisation-runs`, `/plans`, `/teams`, `/assignments`, `/routes`, `/alerts`, `/observations`, `/health`, `/ready`.

## 9. AI/ML boundaries and lifecycle

- **Flood segmentation:** PyTorch U-Net baseline, image tile input, binary flood/water-affected mask initially. Define input band order, normalization, CRS, resolution, tile size, nodata handling, output classes, and georeferencing. Persist model hash/version and preprocessing config. Dataset selection and licences must be documented by implementer; no unlicensed imagery or undisclosed training data.
- **Damage assessment:** optional phase extension requiring paired pre/post imagery and labelled damage dataset. Do not include as a fake MVP feature. Show unavailable until validated.
- **Risk:** XGBoost for tabular features; LSTM only if sufficiently dense time series justifies it. Compare to simple baseline, split temporally to avoid leakage, report metrics by event/geography, calibration, and missing-data behavior. No model is production-capable based only on training accuracy.
- **Human review:** show evidence overlay and uncertainty; allow analyst correction; retain provenance. Do not let model outputs trigger public-facing actions.
- **LLM/LangGraph:** optional for auditable multi-step assistance or narrative drafts. The LLM may summarize saved, cited fields; it must not invent facts, calculate scores/costs, choose actions, or contact responders. Provide deterministic fallback. Store prompt/model version where relevant and label generated text.
- **Monitoring:** record inference latency, failures, model version, input validity and drift indicators. Do not expose sensitive raw imagery publicly.

## 10. Frontend pages

1. Sign-in/demo entry; role and data-mode indicator.
2. Overview dashboard: active events, key metrics, recent analyses, stale/demo badges.
3. Event list and event detail workspace.
4. Map workspace: layer toggles (event boundary, affected area, risk, population, critical facilities, roads, teams/routes); legend, time slider/filter, feature details, source/time panel. Include accessible non-map list/table alternative.
5. Evidence upload and import status page.
6. Analysis jobs/results page with progress, overlays, model/data provenance, review/accept/reject/edit actions.
7. Impact and priority page with component explanations, data coverage, ranked areas, override reason capture.
8. Resource and cost planning page: supply/demand inputs, constraints, scenario comparison, allocation table, cost summary, unmet demand.
9. Phase 2 teams and inventory page; assignment board; route review page.
10. Alert drafts/outbox page with approval and send confirmation; mock/live provider label.
11. Audit/activity and integration/model settings pages for authorized roles.

Support loading, empty, error, stale, unavailable-model, and demo states. Responsive layout; keyboard-operable controls; adequate contrast; do not use colour alone for severity.

## 11. Security, reliability and operations

- Validate all inputs and uploads; limit size/type; sanitize filenames; store outside web root; scan uploads where available.
- Use secrets via environment/secret manager, TLS in deployment, restrictive CORS, secure sessions/tokens, rate limits on auth and upload, least privilege DB user, parameterized queries, dependency pinning, backups and restore instructions.
- Log structured request IDs and errors; redact credentials and sensitive contacts. Audit consequential user actions. Define retention/deletion rules for imagery and personal/contact data.
- Health checks: `/health` (process) and `/ready` (DB and required dependencies). Gracefully report optional model/provider unavailability.
- Provide migration, seed, backup/restore, and deployment runbooks. Never put production credentials or live alert destinations in sample env.

## 12. Test and quality requirements

Implement tests as part of delivery (do not claim a check ran unless it did): domain unit tests for priority/renormalization and optimizer constraints; API validation/auth tests; PostGIS integration tests for intersects/area; upload security tests; contract tests for provider adapters; seeded end-to-end flow; frontend accessibility and essential interaction checks. Include a repeatable demo script and sample data provenance. Use deterministic fixtures. Acceptance cases are in [MILESTONES_AND_ACCEPTANCE.md](MILESTONES_AND_ACCEPTANCE.md).

## 13. Explicit implementation rules for Antigravity

1. First inspect the existing repository and preserve its conventions; do not overwrite user work. If starting empty, scaffold the specified modular monolith.
2. Implement milestones in dependency order from [MILESTONES_AND_ACCEPTANCE.md](MILESTONES_AND_ACCEPTANCE.md). Keep the application runnable at each milestone.
3. Build the vertical slice with seeded demo data before optional integrations or ML. Label all fixtures prominently.
4. Create database migrations and typed validation before UI features that depend on them.
5. Implement model/provider interfaces with unavailable/demo adapters; do not fabricate credentials, trained weights, live data or accuracy.
6. Keep scoring and optimization deterministic, explainable, versioned, and separately testable.
7. Add no autonomous dispatch or unapproved external send path. Require approval state transitions and audit record.
8. Use plain CSS; avoid adding a UI framework. Keep components accessible and maps usable without relying solely on colour.
9. Document every env variable, local start/seed steps, model/data assumptions, limitations, and how to turn off integrations.
10. After each milestone report changed files, run only relevant checks requested/required by repo guidance, list exact results, and identify deferred capabilities. Do not mark unsupported features complete.

## 14. Definition of done

The full project is complete when all Phase 1 acceptance criteria pass; Phase 2 coordination features are implemented behind clear capability/configuration gates; a reviewer can run the demo from documented steps; schemas, migrations, APIs and flows agree; data provenance and human approvals are visible; no user-facing copy overstates model certainty or operational readiness; and deployment, security, backup and limitation notes are present.
