# Local Run Guide

## Prerequisites

- **Full stack with PostGIS:** Docker and Docker Compose v2.
- **Local development without Docker:** Python 3.12+ (compatible down to Python 3.9+), Node.js 20+ / npm 10+. SQLite (`./storage/sdp_dev.db`) is used automatically if PostgreSQL is not configured.

## 1. Environment Configuration

Copy the sample environment file at the repository root:

```bash
cp .env.example .env
```

See [.env.example](file:///Users/chintalapudithanooz/Documents/SDP/.env.example) for all documented variables (`APP_ENV`, `DATA_MODE_DEFAULT`, `DATABASE_URL`, `ENABLE_DEMO_AUTH`, `AUTH_SECRET_KEY`, `FLOOD_MODEL_PATH`, `DAMAGE_MODEL_PATH`, `RISK_MODEL_PATH`, `ROUTING_PROVIDER`, `ALERT_PROVIDER`, `WEATHER_PROVIDER`).

## 2. Running with Docker Compose (PostgreSQL + PostGIS)

```bash
docker compose up --build
docker compose exec api alembic upgrade head
```

Verify:
- Frontend UI: `http://localhost:5173`
- API Health: `GET http://localhost:8000/api/v1/health`
- API Readiness: `GET http://localhost:8000/api/v1/ready` (`"postgis": "ok"`)
- OpenAPI Docs: `http://localhost:8000/docs`

## 3. Running Locally Without Docker (Demo Mode)

### Backend (`api/`)

```bash
cd api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend (`web/`)

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

## 4. Repeatable Demo Credentials & Flow

When `ENABLE_DEMO_AUTH=true` and `DATA_MODE_DEFAULT=demo`, seeded demo users are available (`viewer@demo.local`, `analyst@demo.local`, `coordinator@demo.local`, `approver@demo.local`, `admin@demo.local`, password `DemoPass!2026`, or one-click role sign-in on `/login`).

Run the automated end-to-end demo script:

```bash
cd api
.venv/bin/python3 scripts/run_demo_smoke.py
```

## 5. Turning Off Integrations

Set `FLOOD_MODEL_PATH=`, `DAMAGE_MODEL_PATH=`, `RISK_MODEL_PATH=`, `ROUTING_PROVIDER=none`, `WEATHER_PROVIDER=none`, and `ALERT_PROVIDER=mock` (or `disabled`) to operate cleanly offline without external credentials or outbound sends.
