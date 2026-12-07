#!/usr/bin/env bash
set -euo pipefail

# Logical PostgreSQL + PostGIS backup script for SDP.
# Usage: ./infra/backup/backup_pg.sh [output_dir]

OUT_DIR="${1:-./backups}"
mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${OUT_DIR}/sdp_${STAMP}.dump"

: "${PGHOST:=localhost}"
: "${PGPORT:=5432}"
: "${PGDATABASE:=sdp}"
: "${PGUSER:=sdp}"

echo "Backing up ${PGDATABASE} on ${PGHOST}:${PGPORT} to ${OUT_FILE}..."
pg_dump -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -Fc -f "$OUT_FILE"
sha256sum "$OUT_FILE" > "${OUT_FILE}.sha256" 2>/dev/null || shasum -a 256 "$OUT_FILE" > "${OUT_FILE}.sha256"
echo "Backup complete: ${OUT_FILE}"
