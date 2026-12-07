# Architecture Decisions

## 1. Specification Alignment & Repository Notes

- **Spec pack location:** The authoritative build specifications reside in `SDP_Antigravity_Spec_Pack/` and are preserved untouched as read-only reference documents. Operational and implementation documentation lives in `docs/`.
- **Modular monolith:** Following `SDP_MASTER_SPECIFICATION.md`, the backend is structured as a modular monolith (`api/app/api/v1`, `core`, `db`, `services`, `adapters`, `ml`, `jobs`) to maintain clear domain boundaries without premature microservices.

## 2. Core Technical Decisions

- **Spatial standard:** All stored geometries use WGS84 (`EPSG:4326`) with PostGIS `geometry(Geometry, 4326)` columns + GiST indexes on PostgreSQL (`GeoJSONGeometry` type decorator in `api/app/db/types.py`), with canonical GeoJSON at API boundaries and Shapely validation/intersection fallback when running on SQLite for local dev/tests.
- **Migrations:** Alembic manages all schema changes in `api/app/db/migrations/` (`20261206_0001_m0_foundation`, `20261206_0002_phase1_schema`, `20261206_0003_phase2_schema`).
- **Configuration & secrets:** All runtime settings load from environment variables via `pydantic-settings`. `.env.example` provides safe placeholders; local `.env` files are git-ignored; real credentials are never committed.
- **API conventions:** Versioned under `/api/v1`, returning standard error payloads `{ "error": { "code", "message", "details", "request_id" } }`. `/health` reports process liveness; `/ready` verifies database connectivity and PostGIS availability.
- **Honest capabilities:** `/api/v1/capabilities` reports actual configured states (`not_configured`, `demo`, `baseline`, `mock_only`, `available`). Unconfigured ML models and external providers are never simulated as live or validated.
- **Optimisation & routing:** Cost optimisation uses OR-Tools CBC (`ortools_min_cost`) with a deterministic greedy baseline (`greedy_baseline`); Phase 2 route suggestions use a NetworkX road graph (`road_graph`) incorporating timestamped closures and mandatory non-safety caveats.
- **Python runtime compatibility:** Container builds (`api/Dockerfile`) target Python 3.12+. Source modules use `from __future__ import annotations` and standard typing constructs so local host environments with Python 3.9+ can run tests and dev servers cleanly.
- **Frontend UI:** React + TypeScript + Vite with plain CSS (`web/src/styles/global.css`), Leaflet maps, accessible non-map table alternatives, keyboard-operable controls, and persistent decision-support disclaimers.

## 3. Milestone Status (M0–M7 Complete)

- **M0:** Runnable skeleton, PostGIS Docker Compose, Alembic foundation, `/health`, `/ready`, `/capabilities`, React/Vite UI, docs.
- **M1:** Demo auth/roles, event CRUD + optimistic concurrency, fictional flood demo vertical slice, Leaflet map + legend/provenance/table view, audit log.
- **M2:** Safe evidence upload validation & checksums, analysis job lifecycle, PyTorch U-Net interface (`not_configured` / labelled `demo`), analyst review actions preserving original outputs.
- **M3:** PostGIS/Shapely exposure intersections, `risk-baseline-v1`, explainable `priority-v1` scoring with weight renormalization and `unscored` handling, audited overrides.
- **M4:** Resource/depot/inventory/demand CRUD, OR-Tools CBC + greedy baseline optimisation, scenario comparison, audited plan saving with inventory reservation.
- **M5:** Phase 2 team registry with restricted `contact_ref`, freshness checks, capability-constrained assignment proposals with exclusions, `If-Match` versioned approver decisions.
- **M6:** NetworkX road-graph route suggestions with closure avoidance and caveats, alert drafts, approver approval with `message_hash`, idempotent mock outbox with explicit `CONFIRM SEND` guard.
- **M7:** Production compose example, backup/restore scripts, security/provenance/operations runbooks, frontend Vitest accessibility checks, and repeatable E2E demo smoke verification.
