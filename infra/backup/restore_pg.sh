#!/usr/bin/env bash
set -euo pipefail

# Restore PostgreSQL + PostGIS backup for SDP.
# Usage: ./infra/backup/restore_pg.sh <dump_file>

if [ $# -lt 1 ]; then
  echo "Usage: $0 <dump_file>"
  exit 1
fi

DUMP_FILE="$1"
: "${PGHOST:=localhost}"
: "${PGPORT:=5432}"
: "${PGDATABASE:=sdp}"
: "${PGUSER:=sdp}"

echo "Ensuring PostGIS extension exists on ${PGDATABASE}..."
psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -c "CREATE EXTENSION IF NOT EXISTS postgis;"
echo "Restoring ${DUMP_FILE} into ${PGDATABASE}..."
pg_restore -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" --clean --if-exists "$DUMP_FILE"
echo "Restore complete. Verify readiness via GET /api/v1/ready."
