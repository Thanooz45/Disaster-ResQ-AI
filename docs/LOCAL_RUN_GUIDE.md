# Local Run Guide

## Prerequisites

- **Full stack with PostGIS:** Docker and Docker Compose v2.
- **Local development without Docker:** Python 3.12+ (compatible down to Python 3.9+), Node.js 20+ / npm 10+. SQLite (`./storage/sdp_dev.db`) is used automatically if PostgreSQL is not configured.

## 1. Environment Configuration

Use the sample environment file at the repository root as a reference. If you already
have a `.env`, do not replace it; edit only the integration settings you want to change.
For a new local setup, create `.env` from `.env.example` only when no `.env` exists.

```bash
test -e .env || cp .env.example .env
```

The sample enables `WEATHER_PROVIDER=open_meteo` and `ROUTING_PROVIDER=osrm_street`; alert delivery remains `ALERT_PROVIDER=mock`. See [.env.example](file:///Users/chintalapudithanooz/Documents/SDP/.env.example) for all variables (`APP_ENV`, `DATA_MODE_DEFAULT`, `DATABASE_URL`, `ENABLE_DEMO_AUTH`, `AUTH_SECRET_KEY`, `FLOOD_MODEL_PATH`, `DAMAGE_MODEL_PATH`, `RISK_MODEL_PATH`, `ROUTING_PROVIDER`, `ALERT_PROVIDER`, `WEATHER_PROVIDER`).

### External map and live-data layers

- **Open-Meteo** provides model-based current conditions and forecasts for the event location. It is not a local rain gauge or an official warning feed. Configure with `WEATHER_PROVIDER=open_meteo`; use `WEATHER_PROVIDER=none` to disable requests. See the [Open-Meteo API documentation](https://open-meteo.com/en/docs).
- **OSRM street routing** is enabled in the sample with `ROUTING_PROVIDER=osrm_street`. If the public service is unreachable, the adapter falls back to the local road graph when available. The adapter spaces requests at least 1.05 seconds apart within one API process. The shared OSRM demo server is intended only for reasonable non-commercial use, requests must not exceed 1 per second, and it has no uptime/latency guarantees. This process-local spacing is not a shared quota across multiple workers or instances. The demo server is not suitable for sustained operational traffic; deploy an authorized, managed routing service for operational use. See the [OSRM demo-server policy](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server).
- **NASA LANCE MODIS 2-day flood layer** is an optional map overlay in the event workspace and is off by default. Turn on “NASA MODIS Flood (2-day)” and select a UTC date. It uses NASA GIBS WMTS and needs no API key. The approximate native flood product resolution is 250 m. Optical observations may miss flooding under clouds and must be checked against local observations. See the [NASA flood product overview](https://lance.modaps.eosdis.nasa.gov/flood/) and [GIBS access basics](https://nasa-gibs.github.io/gibs-api-docs/access-basics/).
- **Weather radar** is a separately toggled RainViewer overlay. Satellite imagery, basemaps, weather, radar, and routing are external sources with separate availability and freshness; their presence does not make an incident record live.

The seeded `Demo Kalindi Basin Flood` and records marked `demo` are fictional scenario data. Enabling Open-Meteo or OSRM adds external weather/routing context only; it does not convert the incident, affected areas, model outputs, or resource inventory into verified live data. The MODIS product is an observation layer, not a local flood gauge or an official emergency alert.

### Paired-image damage detection (xBD)

Real damage inference requires all of the following; this repository does not include xBD imagery or pretrained weights:

1. Install the optional inference runtime from `api/` with `pip install -e ".[ml]"`.
2. Set `DAMAGE_MODEL_PATH` to a trusted TorchScript model. Its adjacent sidecar must be named `<model-path>.manifest.json`, match the model SHA-256, identify task `xbd_building_damage_instance_segmentation` and format `torchscript`, and contain the four xBD labels, input/output contracts, and labelled xBD test/held-out metrics described below.
3. Upload two georeferenced RGB GeoTIFFs to the same event with timezone-aware capture times. On the Analysis page, select the earlier image as pre-event and the later one as post-event. The pair must have matching CRS, dimensions, and pixel grid.

The TorchScript model accepts a CPU float tensor shaped `[1, 6, H, W]`: pre-event RGB then post-event RGB, each converted from uint8 to `[0, 1]`. It returns `(masks, labels, scores)` shaped `[1, N, H, W]`, `[1, N]`, and `[1, N]`; class IDs 0–3 map to `no-damage`, `minor-damage`, `major-damage`, and `destroyed`. Thresholds come from the verified manifest. The model manifest must include `evaluation.dataset` (`xBD` or `xView2`), a held-out `evaluation.split`, `evaluation.labelled: true`, positive `sample_count`, and `metrics` containing `macro_f1` plus an F1 value for each class. The inference code verifies the manifest and artifact hash; these metadata are not an independent certification of model quality.

Outputs are proposed damage observations, clipped to the event area, and require analyst review. The demo button remains synthetic and does not use imagery or a model. Until the optional runtime, model artifact/manifest, and paired images are supplied, the capability correctly remains `not_configured`; the application does not download xBD data or train a model automatically.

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
test -e .env.local || cp .env.example .env.local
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

Set `FLOOD_MODEL_PATH=`, `DAMAGE_MODEL_PATH=`, `RISK_MODEL_PATH=`, `ROUTING_PROVIDER=none`, `WEATHER_PROVIDER=none`, and `ALERT_PROVIDER=mock` to disable model paths, external routing/weather requests, and external alert delivery. `ROUTING_PROVIDER=road_graph` keeps local graph routing when road data is present. Turn off the NASA and weather-radar overlays in the map UI to stop their tile requests. Map tile basemaps are external too; select locally available/offline layers or configure approved tiles for offline operation.
