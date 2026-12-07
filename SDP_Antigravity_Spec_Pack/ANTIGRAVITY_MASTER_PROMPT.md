# Master Antigravity Prompt — SDP Build

You are implementing the **SDP — Disaster Intelligence, Cost Optimisation and Emergency Response** application in this repository. Read these project documents before coding:

1. `docs/SDP_MASTER_SPECIFICATION.md`
2. `docs/DATA_AND_API_CONTRACTS.md`
3. `docs/FLOWCHARTS.md`
4. `docs/MILESTONES_AND_ACCEPTANCE.md`

## Mission

Build the application incrementally as a maintainable modular monolith. Phase 1 delivers flood-focused disaster evidence intake, affected-area mapping, impact/risk analysis, explainable priority scoring and cost-optimised resource planning. Phase 2 adds response-team registry and allocation proposals, route recommendations, human-approved alert drafts/outbox, and monitoring.

## Required technologies

- React + Vite, plain CSS, Leaflet.
- Python FastAPI + Pydantic + SQLAlchemy + Alembic.
- PostgreSQL + PostGIS.
- PyTorch U-Net interface for flood segmentation; do not pretend trained weights exist. Optional damage detection only with a suitable labelled dataset and evaluated model.
- XGBoost/LSTM risk predictors only where time-series data and evaluation support them.
- OR-Tools for constrained allocation and NetworkX for routes where useful; a transparent deterministic baseline is acceptable for the demo.
- LangGraph is optional only for a truly stateful multi-step orchestration. No LLM is needed for deterministic calculations.

## Non-negotiable product boundaries

- This is decision-support software. Never autonomously dispatch teams or emergency services.
- Never send a real alert without explicit human approval and a separate confirmation at send time. Keep a mock outbox as the default.
- Never claim a suggested route is safe.
- Never fabricate model accuracy, live data, training data, provenance, confidence, external credentials or operational readiness.
- Label all synthetic/demo data and every report/map state derived from it. Include source, timestamp, freshness, assumptions and limitations.
- Unknown information must remain unknown; do not convert it to zero. No known priority components means `unscored`.
- Keep the `sources/` directory read-only; do not rename, move, delete or edit synced project files.

## Implementation method

1. Inspect the repository and existing instructions before modifying anything. Preserve existing user work and established conventions.
2. Follow milestone order in `docs/MILESTONES_AND_ACCEPTANCE.md`. Do not skip directly to Phase 2, ML, live integrations, or polish while Phase 1 foundations are incomplete.
3. At each milestone keep the app runnable and update setup notes, API docs, migrations and capability flags together.
4. Begin with the seeded demo vertical slice. Use adapters and explicit `not_configured`/`demo` states for unavailable models and providers.
5. Implement database constraints and API validation before dependent UI actions. Keep business rules in backend services, not duplicated in React.
6. Add deterministic domain tests for scoring and optimization, spatial tests, API authorization/validation tests, adapter failure tests, and an end-to-end seeded demo flow.
7. Use accessible plain CSS UI with responsive layouts, map legends, and a table/list alternative to map-only information.
8. Protect uploads, secrets, personal contact/location data and approval actions as specified. Add audit entries for overrides, plan approvals, assignment approvals and alert actions.
9. Do not add a live external integration unless a real supported provider and credentials are explicitly configured; disabled integrations must fail safely.
10. After each milestone, summarize: what is implemented, files changed, setup/run instructions, checks actually executed with exact results, limitations, and next milestone. Never say a feature is complete when it is only mocked or unavailable.

## First task

Inspect the current repository and report a concise implementation plan against milestones M0–M7. Then implement **M0 only**: provide a runnable skeleton, configuration example, migrations foundation, health/readiness endpoints, and setup instructions while preserving existing files. Before editing, identify any repository instruction that conflicts with this brief and explain the conflict. Do not ask the user to make routine architecture choices covered by these documents.
