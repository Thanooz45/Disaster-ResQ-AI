# Deployment, Backup, Restore & Operations Runbook

## 1. Production Configuration Requirements

Before running in non-demo environments (`APP_ENV=production`), configure via environment variables or a secret manager (never commit secrets):

1. `APP_ENV=production`
2. `DATA_MODE_DEFAULT=operational`
3. `ENABLE_DEMO_AUTH=false`
4. `AUTH_SECRET_KEY` set to a 256-bit cryptographically random secret
5. `DATABASE_URL` pointing to a least-privilege PostgreSQL 16 + PostGIS 3.4+ role over TLS (`?sslmode=require`)
6. `CORS_ORIGINS` restricted to the exact production frontend origin(s)
7. Terminate TLS at the reverse proxy (e.g., Nginx/Caddy/Ingress) in front of `api` and `web`
8. Keep `ALERT_PROVIDER=disabled` or `mock` until an external provider and governance sign-off are explicitly enabled

## 2. Database Migrations & Seed

```bash
# Apply migrations
cd api
alembic upgrade head

# Demo-only seed (never run in production!)
python -m app.db.seed
```

## 3. Backup & Restore

- **Backup:** Run [infra/backup/backup_pg.sh](file:///Users/chintalapudithanooz/Documents/SDP/infra/backup/backup_pg.sh) on a scheduled cron/job to produce compressed custom dumps (`pg_dump -Fc`) with SHA-256 checksums, plus snapshot `UPLOAD_DIR`.
- **Restore:** Run [infra/backup/restore_pg.sh](file:///Users/chintalapudithanooz/Documents/SDP/infra/backup/restore_pg.sh) into a target PostGIS database, then run `alembic upgrade head` and verify `GET /api/v1/ready` returns `200 OK` with `"postgis": "ok"`.

## 4. Health, Readiness & Degraded Modes

- `GET /api/v1/health` — Liveness probe (`200 OK` while FastAPI process is up).
- `GET /api/v1/ready` — Readiness probe (`200 OK` when DB & PostGIS respond; `503` otherwise without leaking connection strings).
- `GET /api/v1/capabilities` — Reports real capability states (`not_configured`, `demo`, `baseline`, `mock_only`, `available`).
- Unconfigured integrations (ML weights, external weather, disabled alert/routing providers) fail safely and never fabricate live data.
