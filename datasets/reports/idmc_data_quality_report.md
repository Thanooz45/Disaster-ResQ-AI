# IDMC India Displacement Events — Data Quality Report

- **Source file (unmodified):** `datasets/raw/ind_idmc_idu_events.csv`
- **Generated at (UTC):** `2026-12-06T07:19:50.282802+00:00`
- **Total raw rows:** `923`
- **Displacement date span:** `2025-01-02` to `2026-11-05`
- **Rows missing valid WGS84 coordinates:** `0`

## Breakdown by Displacement Type
- `Disaster`: `908`
- `Conflict`: `15`

## Breakdown by Figure Role
- `Recommended figure`: `891`
- `Triangulation`: `32`

## Breakdown by Combined Hazard/Event Type
- `Flood`: `801`
- `Storm`: `95`
- `Other situations of violence (OSV)`: `7`
- `Non-International armed conflict (NIAC)`: `6`
- `Earthquake`: `5`
- `Mass Movement`: `3`
- `Extreme Temperature`: `2`
- `International armed conflict (IAC)`: `2`
- `Wildfire`: `1`
- `Erosion`: `1`

## Processed Flood Event Summary
- **Distinct Disaster Flood Events (`Recommended figure` only):** `434`
- **Outputs:** `datasets/processed/india_flood_events.json` and `datasets/processed/india_flood_events.csv`

## Methodological Limitations
- `Triangulation` rows are excluded from event totals to avoid double-counting against `Recommended figure` rows.
- Coordinates in IDMC exports are administrative centroids (ADM1/ADM2/ADM3), not flood inundation boundaries.
- Per `datasets/README.md`, reported displacement counts must **not** be treated as direct flood-risk ML labels without paired hazard/exposure ground truth.
