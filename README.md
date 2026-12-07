# SDP — Disaster Intelligence, Cost Optimisation and Emergency Response

Decision-support platform for flood disaster evidence intake, affected-area mapping, impact/priority scoring, cost-optimised resource planning (**Phase 1**), and human-approved response coordination (**Phase 2**).

> **Decision-support boundary:** This software never autonomously dispatches emergency services, certifies a route as safe, or sends external public alerts without explicit human approval and an enabled integration.

## Repository Layout

- [web/](file:///Users/chintalapudithanooz/Documents/SDP/web) — React + Vite + TypeScript + plain CSS + Leaflet UI
- [api/](file:///Users/chintalapudithanooz/Documents/SDP/api) — FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic + OR-Tools + NetworkX + Shapely
- [infra/](file:///Users/chintalapudithanooz/Documents/SDP/infra) — Docker, PostGIS init SQL, backup/restore scripts, production compose example
- [docs/](file:///Users/chintalapudithanooz/Documents/SDP/docs) — Architecture decisions, local run guide, deployment/operations, security & provenance
- [SDP_Antigravity_Spec_Pack/](file:///Users/chintalapudithanooz/Documents/SDP/SDP_Antigravity_Spec_Pack) — Authoritative project build specifications (read-only)

## Quick Start (Docker Compose — PostgreSQL + PostGIS)

```bash
cp .env.example .env
docker compose up --build
docker compose exec api alembic upgrade head
```

- Frontend: `http://localhost:5173`
- API Health / Readiness / Capabilities: `http://localhost:8000/api/v1/health`, `/ready`, `/capabilities`
- OpenAPI Docs: `http://localhost:8000/docs`

## Local Quick Start (Without Docker)

See [docs/LOCAL_RUN_GUIDE.md](file:///Users/chintalapudithanooz/Documents/SDP/docs/LOCAL_RUN_GUIDE.md). With default settings, the backend uses local SQLite (`./storage/sdp_dev.db`) and automatically seeds the fictional demo scenario (`Demo Kalindi Basin Flood`) when `ENABLE_DEMO_AUTH=true` and `DATA_MODE_DEFAULT=demo`.

## Run Tests & Build Checks

```bash
# Backend unit, geospatial, optimisation, security, adapter & E2E tests
cd api && .venv/bin/pytest -v

# Frontend TypeScript & Vite build
cd web && npm run build
```

## Documentation Index

- [docs/ARCHITECTURE_DECISIONS.md](file:///Users/chintalapudithanooz/Documents/SDP/docs/ARCHITECTURE_DECISIONS.md)
- [docs/LOCAL_RUN_GUIDE.md](file:///Users/chintalapudithanooz/Documents/SDP/docs/LOCAL_RUN_GUIDE.md)
- [docs/DEPLOYMENT_AND_OPERATIONS.md](file:///Users/chintalapudithanooz/Documents/SDP/docs/DEPLOYMENT_AND_OPERATIONS.md)
- [docs/SECURITY_AND_PROVENANCE.md](file:///Users/chintalapudithanooz/Documents/SDP/docs/SECURITY_AND_PROVENANCE.md)
