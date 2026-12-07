# SDP — Data Model and API Contracts

Companion to [SDP_MASTER_SPECIFICATION.md](SDP_MASTER_SPECIFICATION.md). Field names below are normative starting contracts. Extend compatibly and document deviations.

## 1. Shared conventions

- IDs: UUID strings. Dates: ISO-8601 UTC. Coordinates: GeoJSON WGS84 (`EPSG:4326`). Distances: metres; area: square metres; currency: explicit ISO 4217 code.
- Every sourced datum includes `data_mode`, `source_name`, `observed_at`, `received_at`, `freshness`, and optional `source_record_id` / `licence`.
- `data_mode`: `demo | uploaded | external | operational`; `freshness`: `current | stale | unknown`.
- Paginated collection: `{ "items": [], "next_cursor": null }`. Error: `{ "error": { "code": "VALIDATION_ERROR", "message": "...", "details": {}, "request_id": "..." } }`.
- Use optimistic concurrency (`version` integer or `updated_at` precondition) for edits to plans and events.

## 2. Relational entities

| Entity | Key fields and constraints |
|---|---|
| `users` | `id`, `email` unique, `display_name`, `password_hash` or external identity, `is_active`, timestamps. Never store plaintext passwords. |
| `roles`, `user_roles` | role enum/name; many-to-many assignment. API enforces role. |
| `events` | `id`, `name`, `hazard_type`, `status`, `area_of_interest` geometry, `started_at`, `observed_at`, `description`, `created_by`, `data_mode`, `version`. Status: `draft/active/contained/closed/archived`. |
| `evidence_assets` | `id`, `event_id`, `kind`, `filename`, `media_type`, `size_bytes`, `sha256`, `storage_uri`, `footprint`, `crs`, `captured_at`, provenance fields, `upload_status`. No public storage URI. |
| `data_sources` | provider/owner, dataset name, licence, coverage, resolution, update cadence, configured state. |
| `reference_layers` | source ID, layer type, valid time, geometry/raster URI, schema, provenance. |
| `analysis_jobs` | event, job type, input asset IDs, status, progress, started/completed times, error code, model version/config, created_by. Status: `queued/running/succeeded/failed/cancelled/unavailable`. |
| `affected_areas` | event, analysis job, geometry, class, area_m2, confidence nullable, review status, source provenance. Preserve proposed and reviewed versions. |
| `damage_observations` | geometry, category, severity, confidence nullable, evidence IDs, model/version, review state. Omit when capability unavailable. |
| `risk_estimates` | event, geometry, score/category, horizon start/end, factors JSONB, model/baseline version, input freshness summary, limitations, provenance. |
| `impact_assessments` | event/area, population estimate nullable, facility counts JSONB or normalized child rows, calculation method, reference date, spatial resolution, coverage, provenance. |
| `priority_assessments` | event/area, score nullable, rank nullable, weights/version, component scores and known mask, coverage, computed_at. `unscored` is explicit. |
| `priority_overrides` | assessment ID, previous/new rank or score, reason, actor, time. Append-only. |
| `resource_types` | name, unit, category, currency, default unit cost nullable. |
| `depots` | name, point geometry, status, capacity metadata, provenance. |
| `inventory` | depot/resource, quantity, reserved quantity, unit cost, version; check `0 <= reserved <= quantity`. |
| `demands` | event/area/resource, requested quantity, priority weight, assumptions, entered_by. |
| `optimisation_runs` | event, scenario name, algorithm/solver/version, objective, constraints, status, cost total/currency, assumptions, input snapshot/hash, created_by. |
| `allocations` | run, depot, area, resource, quantity, transport cost, supply cost, unmet quantity, rationale. |
| Phase 2: `response_teams` | name/callsign, capabilities, capacity, availability, status, base point, contact reference restricted. |
| Phase 2: `team_locations` | team, point, observed_at, source, freshness. Keep location history access restricted. |
| Phase 2: `tasks` | event/area, type, priority, required capability, people/resources, status, requested time. |
| Phase 2: `team_assignments` | team/task, proposed/approved/declined/active/completed status, approver/time, rationale, version. |
| Phase 2: `route_recommendations` | assignment, geometry, provider/graph version, distance, ETA nullable, closures used, generated_at, caveats, review status. |
| Phase 2: `alerts` | event, audience, channel, language, body, source facts, expires_at, draft/approved/sending/sent/failed/cancelled, created_by, approver/time. |
| Phase 2: `alert_deliveries` | alert, provider, idempotency key unique, result, sent_at, error, external ID. Do not store unnecessary recipient-level PII. |
| `observations` | event, type, geometry, value, unit, observed_at, source, entered_by, review status. |
| `model_registry` | name, version, task, artifact hash/URI, training data reference, preprocessing, labels, status, limitations. |
| `model_evaluations` | model version, dataset/split, metrics, geography/event breakdown, calibration, evaluator, report URI. |
| `audit_log` | actor, action, entity type/id, timestamp, request ID, before/after safe diff, reason. Append-only. |

Add GiST indexes to spatial columns; B-tree indexes on event/time/status foreign keys; unique constraints for external IDs/idempotency; database migrations are required for all schema changes.

## 3. Example contracts

### Create event — `POST /api/v1/events`

Request:

```json
{
  "name": "Demo River Flood",
  "hazard_type": "flood",
  "status": "active",
  "area_of_interest": {
    "type": "Polygon",
    "coordinates": [[[77.58, 12.96], [77.62, 12.96], [77.62, 12.99], [77.58, 12.99], [77.58, 12.96]]]
  },
  "started_at": "2026-12-06T04:00:00Z",
  "observed_at": "2026-12-06T04:30:00Z",
  "description": "Synthetic training scenario",
  "data_mode": "demo"
}
```

Response `201`: event object with `id`, `version`, timestamps, provenance and geometry. Reject invalid geometry and unsupported hazard types with `422`.

### Start analysis — `POST /api/v1/events/{event_id}/analysis-jobs`

```json
{
  "job_type": "flood_segmentation",
  "evidence_asset_ids": ["a2c8..."],
  "model_version": "default",
  "options": {"tile_size": 512}
}
```

Response `202`:

```json
{
  "id": "f1a0...",
  "event_id": "8bd3...",
  "job_type": "flood_segmentation",
  "status": "unavailable",
  "progress": 0,
  "capability": "not_configured",
  "message": "No compatible trained model is configured.",
  "created_at": "2026-12-06T05:00:00Z"
}
```

When configured, return `queued`; poll `GET /api/v1/analysis-jobs/{job_id}`. Results link to saved affected-area features and include source/model details.

### Priority assessment — `GET /api/v1/events/{event_id}/priorities`

```json
{
  "items": [{
    "area_id": "b441...",
    "score": 82.5,
    "rank": 1,
    "status": "scored",
    "components": {
      "population_exposure": {"score": 90, "weight": 0.35, "known": true},
      "severity": {"score": 80, "weight": 0.30, "known": true},
      "critical_facilities": {"score": null, "weight": 0.20, "known": false},
      "access_isolation": {"score": 70, "weight": 0.15, "known": true}
    },
    "coverage": 0.8,
    "method_version": "priority-v1",
    "data_mode": "demo",
    "limitations": ["Facility exposure layer unavailable; known weights were renormalized."]
  }],
  "next_cursor": null
}
```

### Optimise costs — `POST /api/v1/events/{event_id}/optimisation-runs`

```json
{
  "scenario_name": "Budget-limited demo",
  "currency": "INR",
  "budget": 250000,
  "demands": [{"area_id": "b441...", "resource_type_id": "water...", "quantity": 100, "priority_weight": 1.0}],
  "constraints": {"allow_unmet_demand": true},
  "algorithm": "ortools_min_cost"
}
```

Response `202` with run ID/status. `GET /api/v1/optimisation-runs/{id}` returns status, allocations, unmet demand, cost breakdown, assumptions, solver status (`optimal/feasible/infeasible/unavailable`), input snapshot hash and limitations. Validate nonnegative quantities and one currency per run.

### Phase 2 proposed assignment — `POST /api/v1/events/{event_id}/assignment-proposals`

Input: task IDs, team IDs or `auto_select`, objective, and constraints. Output is a proposal with suitability/exclusion explanations and `status: proposed`. `POST /api/v1/team-assignments/{id}/approve` requires approver role, `If-Match` version and reason; creates an audit entry. Approval records coordination intent only; it does not contact or dispatch a team.

### Alert lifecycle

- `POST /api/v1/events/{id}/alerts` creates a `draft` from reviewed source facts.
- `POST /api/v1/alerts/{id}/approve` records approver and immutable message hash.
- `POST /api/v1/alerts/{id}/send` requires approver role, confirmation token/phrase, idempotency key, enabled provider, and explicit per-send confirmation. Disabled provider returns `409 PROVIDER_DISABLED`; demo provider writes to mock outbox only.
- `GET /api/v1/alerts/{id}` exposes status and delivery results, never secrets.

## 4. Minimum API route inventory

| Method/path | Purpose |
|---|---|
| `GET /health`, `GET /ready` | Liveness/readiness; expose dependency state safely. |
| `POST /auth/session`, `DELETE /auth/session`, `GET /auth/me` | Authentication/session. |
| `GET/POST /events`, `GET/PATCH /events/{id}`, `POST /events/{id}/archive` | Event lifecycle. |
| `POST /events/{id}/evidence`, `GET /events/{id}/evidence`, `GET /evidence/{id}` | Validated upload and metadata. |
| `GET/POST /events/{id}/analysis-jobs`, `GET /analysis-jobs/{id}`, `POST /analysis-jobs/{id}/cancel` | Analysis lifecycle. |
| `GET /events/{id}/affected-areas`, `POST /affected-areas/{id}/review` | Results and human review. |
| `POST /events/{id}/impact-assessments`, `GET /events/{id}/impact-assessments` | Exposure calculations. |
| `GET /events/{id}/risk-estimates`, `GET /events/{id}/priorities`, `POST /priority-assessments/{id}/override` | Risk/priority and audited override. |
| `GET/POST /resource-types`, `GET/POST /depots`, `GET/PATCH /inventory`, `GET/POST /events/{id}/demands` | Resource inputs. |
| `POST /events/{id}/optimisation-runs`, `GET /optimisation-runs/{id}`, `POST /optimisation-runs/{id}/save-plan` | Plan generation and persistence. |
| Phase 2: `/teams`, `/tasks`, `/assignment-proposals`, `/team-assignments`, `/routes` | Coordination proposals and review. |
| Phase 2: `/alerts`, `/observations` | Alert drafts, approvals, outbox, updates. |
| `GET /audit-log`, `GET /capabilities` | Role-gated audit and configured capability flags. |

## 5. Capability response

`GET /api/v1/capabilities` should be safe to expose to signed-in users and drive honest UI states:

```json
{
  "flood_segmentation": {"state": "demo", "model_version": null},
  "damage_detection": {"state": "not_configured", "model_version": null},
  "risk_prediction": {"state": "baseline", "model_version": "risk-baseline-v1"},
  "optimisation": {"state": "available", "solver": "ortools", "mode": "demo_data"},
  "routing": {"state": "not_configured", "provider": null},
  "alert_delivery": {"state": "mock_only", "provider": "mock"}
}
```
