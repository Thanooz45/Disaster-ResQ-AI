# SDP — Milestones, Testing and Acceptance

Companion to [SDP_MASTER_SPECIFICATION.md](SDP_MASTER_SPECIFICATION.md).

## Build order

### M0 — Repository and runnable skeleton

Deliver: inspect existing repo; document architecture decisions; React/Vite frontend; FastAPI service; PostgreSQL/PostGIS Docker Compose; migrations; health/readiness; `.env.example`; local run guide.

Accept when a developer can start all services from a clean checkout using documented steps, database migrations apply, and frontend can reach API health. No credentials are committed.

### M1 — Event and demo vertical slice

Deliver: authentication/demo mode with roles; event CRUD; clearly fictional flood demo data; map with event boundary, affected area, legend, provenance and data-mode badges; event detail and audit basics.

Accept when the user can open the seeded scenario, inspect its source/age/limitations, create a new event, and see validation errors without losing entered data. API permission checks block unauthorized changes.

### M2 — Evidence intake and analysis job interface

Deliver: safe upload validation and metadata; evidence list; job lifecycle; capability response; demo/unavailable segmentation adapter; analysis result review states.

Accept when invalid files are rejected safely, valid assets retain checksum and provenance, model-unavailable status is honest, demo result is visibly synthetic, and analyst accept/reject actions are audited.

### M3 — Impact, risk and priority

Deliver: PostGIS exposure calculations; source-aware impact estimates; baseline risk interface; explainable priority calculation and overrides.

Accept when spatial tests validate intersections/area; missing components are excluded and weights renormalized; zero valid components yields `unscored`; UI shows coverage, method version, sources and override reason.

### M4 — Cost optimisation (Phase 1 completion)

Deliver: resource/depot/inventory/demand screens and APIs; OR-Tools or clearly labelled deterministic baseline; scenario comparison; saved plan/report.

Accept when constraints and units validate; allocations never exceed available stock; budget behavior is correct; infeasible/unmet demand is visible; solver status and costs are explicit; reviewed plan is auditable. This is the first complete project demo milestone.

### M5 — Team registry and assignment proposals

Deliver: teams, capabilities, status/location freshness, response tasks, assignment optimizer/rules, human approval workflow.

Accept when unavailable/stale teams are excluded or clearly flagged, every suggestion includes rationale, unmet tasks are shown, approvals are role-checked and audited, and no dispatch action exists.

### M6 — Route suggestions and alert outbox

Deliver: route adapter and/or road-graph baseline; route review UI; alert drafts, approval lifecycle and mock outbox; idempotency and audit.

Accept when route provider/source/timestamp and caveat are visible, missing route data yields unavailable, mock send cannot reach external recipients, and any configured live send requires explicit approver confirmation and produces a delivery record.

### M7 — Live monitoring hardening and deployment

Deliver: configured external adapters only if credentials/data are available; polling refresh and stale state; deployment configuration; backup/restore; security and operator runbooks; final end-to-end demo.

Accept when deployment can be configured without code edits, integration failures degrade safely, backup restore is documented, secrets stay out of logs/source, and demo/live data are distinguishable on every relevant page.

## Required validation by area

- **Scoring:** fixed known inputs produce deterministic scores; missing dimensions renormalize; none known gives unscored; override retains original result and reason.
- **Geospatial:** valid geometry/CRS handling, PostGIS intersection, area computation, invalid polygon rejection, no geometry silently shifted.
- **Optimisation:** capacity, stock, budget, integer/continuous unit rules, infeasible demand, zero demand, solver timeout/failure and repeatability.
- **APIs/security:** authentication and role matrix; schema validation; upload restrictions; idempotent alert sends; race/concurrency checks for inventory and approvals.
- **Frontend:** loading/empty/error/stale/unavailable states; map legend and table alternative; keyboard and screen-reader labels for key actions.
- **Adapters:** timeout, unavailable provider, malformed response, retry boundaries and provenance retention.
- **End-to-end:** seeded scenario from event through reviewed boundary, priority, cost plan and Phase 2 mock outbox without external calls.

## Final acceptance checklist

- [ ] Phase 1 works end-to-end with labelled demo inputs and no external credentials.
- [ ] Phase 1 reports disclose data source/date, assumptions, model/baseline version, uncertainty/limitations and known-data coverage.
- [ ] Phase 1 cost plan includes allocations, estimated costs, constraints and unmet demand.
- [ ] Phase 2 includes team registry, allocation proposals, route recommendations, alert approval/outbox and update monitoring.
- [ ] No autonomous emergency service dispatch or unapproved live alert send is possible.
- [ ] All consequential edits, overrides, approvals and send attempts are auditable.
- [ ] API contracts, migrations and UI fields agree; docs match actual behavior.
- [ ] Local setup, seed, deployment, backup/restore and integration configuration are documented.
- [ ] Model performance is reported only when evaluated on appropriate held-out data; unavailable capabilities are labelled unavailable.
- [ ] All checks reported by the implementer include exact command/action and result; failures and deferred items are disclosed.
