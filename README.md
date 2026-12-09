# Disaster ResQ AI

**Disaster ResQ AI** is a decision-support platform for flood and multi-hazard emergency response. It combines event and evidence management, geospatial analysis, explainable impact prioritisation, cost-aware resource planning, human-approved coordination, and auditable alert drafting.

The project provides a working fictional demo and production-oriented controls. It does not replace emergency authorities or autonomous emergency systems.

> **Safety boundary:** The software never autonomously dispatches services, certifies a route as safe, or sends an external public alert. Dispatch, routes, recommendations, and alerts require configured integrations and explicit human approval.

## Highlights

- **Event workspace** — create and inspect disaster events, affected areas, evidence, maps, and audit history.
- **Evidence intake** — upload files safely, calculate checksums, track provenance, and preserve original analysis outputs.
- **Geospatial analysis** — run WGS84/PostGIS or local Shapely intersections to estimate exposure and affected areas.
- **Impact and priorities** — use explainable risk and priority baselines, with weight overrides and audited review.
- **Resource planning** — manage depots, inventory, demands, and plans; compare greedy and OR-Tools cost optimisation results.
- **Coordination** — propose capability-constrained team assignments, route suggestions, and coordination actions.
- **Alert workflow** — draft alerts, capture an approver decision and message hash, and use the idempotent mock outbox before any real integration.
- **Operational transparency** — expose actual provider/model capabilities so unconfigured services are not presented as live.

## Demo Workflow

The seeded `Demo Kalindi Basin Flood` scenario demonstrates the complete decision-support flow:

1. Sign in with a demo role.
2. Open the event and review its affected areas and provenance.
3. Add or inspect evidence.
4. Run available synthetic or configured analysis.
5. Review impact and priority scores.
6. Generate and compare resource plans.
7. Review proposed team assignments and routes.
8. Draft, approve, and send only through an enabled alert integration.

The seeded users are:

| Demo role | Email |
| --- | --- |
| Viewer | `viewer@demo.local` |
| Analyst | `analyst@demo.local` |
| Coordinator | `coordinator@demo.local` |
| Approver | `approver@demo.local` |
| Admin | `admin@demo.local` |

All demo accounts use the password `DemoPass!2026`. Demo authentication is intended only for local or isolated demonstration environments.

## Technology Stack

### Backend

- Python 3.9+ for local development; Python 3.12+ for container builds
- FastAPI and Pydantic v2
- SQLAlchemy 2 and Alembic
- PostgreSQL/PostGIS or local SQLite
- Shapely and NetworkX
- OR-Tools CBC optimisation
- Optional NumPy, PyTorch, and Rasterio ML runtime

### Frontend

- React 18
- TypeScript
- Vite
- React Router
- Leaflet
- Plain CSS
- Vitest and Testing Library

## Repository Layout

- [`api/`](api/) — FastAPI application, services, adapters, ML interfaces, database models, migrations, and tests.
- [`web/`](web/) — React and TypeScript decision-support interface.
- [`infra/`](infra/) — PostGIS initialisation, Docker production Compose example, and PostgreSQL backup/restore scripts.
- [`docs/`](docs/) — architecture, local setup, deployment, operations, security, and provenance documentation.
- [`datasets/`](datasets/) — source data, imagery references, processed datasets, model notes, and reports.
- [`SDP_Antigravity_Spec_Pack/`](SDP_Antigravity_Spec_Pack/) — project specification and milestone reference documents.

## Quick Start with Docker

Docker Compose v2 requires Docker, Docker Compose, and a host that can run PostGIS.

```bash
test -e .env || cp .env.example .env
docker compose up --build
docker compose exec api alembic upgrade head
```

Open:

- Frontend: http://localhost:5173
- API OpenAPI: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health
- Readiness: http://localhost:8000/api/v1/ready
- Capabilities: http://localhost:8000/api/v1/capabilities

The default Compose setup runs PostgreSQL/PostGIS, the FastAPI API, and the Vite frontend.

## Local Development Without Docker

Backend:

```bash
cd api
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Frontend:

```bash
cd web
test -e .env.local || cp .env.example .env.local
npm install
npm run dev
```

When PostgreSQL is not configured, the backend uses `api/storage/sdp_dev.db`. The local demo scenario is seeded when `DATA_MODE_DEFAULT=demo` and `ENABLE_DEMO_AUTH=true`.

For the complete environment, integration, model, and operational setup, see the [Local Run Guide](docs/LOCAL_RUN_GUIDE.md).

## Configuration

Copy `.env.example` to `.env` once for a new local setup, then keep real secrets outside source control.

Important groups of settings include:

- `DATABASE_URL`, `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD`
- `ENABLE_DEMO_AUTH`, `AUTH_SECRET_KEY`, and `SESSION_TTL_MINUTES`
- `DATA_MODE_DEFAULT` and upload limits
- `FLOOD_MODEL_PATH`, `DAMAGE_MODEL_PATH`, and `RISK_MODEL_PATH`
- `ROUTING_PROVIDER`, `WEATHER_PROVIDER`, and `ALERT_PROVIDER`
- `LLM_PROVIDER` and `LLM_API_KEY`
- Frontend API and map tile variables

Safe defaults keep unconfigured models, routing, weather, and alert delivery clearly marked. Set `ALERT_PROVIDER=mock` until a reviewed external delivery integration is available.

## Tests and Build Checks

Backend:

```bash
cd api
.venv/bin/python -m pytest -v
```

Frontend test suite:

```bash
cd web
npm test
```

Frontend production build:

```bash
cd web
npm run build
```

Repeatable API and demo smoke verification:

```bash
cd api
.venv/bin/python scripts/run_demo_smoke.py
```

## External Providers and Models

- Open-Meteo may provide weather context, but it is not an official warning feed.
- OSRM may provide public-demo routing context and must not be treated as a verified or safe operational route.
- NASA GIBS MODIS flood imagery is an optional observation layer, not a local flood gauge or public alert.
- The risk baseline is deterministic and explainable; the included IDMC export is not sufficient to certify an operational ML risk model.
- Flood and damage model weights are optional and require a valid trusted artifact and manifest.
- Map basemaps, radar, and other external tiles may generate network requests and require approved sources for operational use.

Capabilities are reported by `/api/v1/capabilities` and UI status pages. Synthetic demo output and unconfigured integrations must not be interpreted as verified live analysis.

## Documentation

- [Architecture Decisions](docs/ARCHITECTURE_DECISIONS.md)
- [Local Run Guide](docs/LOCAL_RUN_GUIDE.md)
- [Deployment and Operations](docs/DEPLOYMENT_AND_OPERATIONS.md)
- [Security and Provenance](docs/SECURITY_AND_PROVENANCE.md)
- [Project Datasets](datasets/README.md)
- [Project Specifications](SDP_Antigravity_Spec_Pack/SDP_MASTER_SPECIFICATION.md)
