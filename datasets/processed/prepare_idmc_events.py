"""Reproducible processor for raw IDMC India displacement CSV (keeps raw/ read-only).

Generates:
- datasets/processed/india_disaster_events.json
- datasets/processed/india_flood_events.csv
- datasets/reports/idmc_data_quality_report.md
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
RAW_CSV = ROOT / "datasets" / "raw" / "ind_idmc_idu_events.csv"
PROCESSED_DIR = ROOT / "datasets" / "processed"
REPORTS_DIR = ROOT / "datasets" / "reports"


def _make_bbox_polygon(lat: float, lon: float, half_deg: float = 0.08) -> Dict[str, Any]:
    min_lon = max(-180.0, round(lon - half_deg, 6))
    max_lon = min(180.0, round(lon + half_deg, 6))
    min_lat = max(-90.0, round(lat - half_deg, 6))
    max_lat = min(90.0, round(lat + half_deg, 6))
    return {
        "type": "Polygon",
        "coordinates": [[[min_lon, min_lat], [max_lon, min_lat], [max_lon, max_lat], [min_lon, max_lat], [min_lon, min_lat]]],
    }


def main() -> None:
    if not RAW_CSV.is_file():
        raise FileNotFoundError(f"Missing raw input file: {RAW_CSV}")

    total_rows = 0
    type_counts: Counter = Counter()
    role_counts: Counter = Counter()
    subtype_counts: Counter = Counter()
    missing_coords = 0
    min_date = None
    max_date = None

    grouped_floods: Dict[str, List[Dict[str, str]]] = defaultdict(list)

    with RAW_CSV.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_rows += 1
            d_type = (row.get("displacement_type") or "Unknown").strip()
            role = (row.get("role") or "Unknown").strip()
            combined = (row.get("combined_type") or row.get("type") or "Unknown").strip()
            type_counts[d_type] += 1
            role_counts[role] += 1
            subtype_counts[combined] += 1

            d_date = (row.get("displacement_date") or "").strip()
            if d_date:
                if min_date is None or d_date < min_date:
                    min_date = d_date
                if max_date is None or d_date > max_date:
                    max_date = d_date

            try:
                lat = float(row.get("latitude") or "")
                lon = float(row.get("longitude") or "")
                has_coords = -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0
            except ValueError:
                has_coords = False

            if not has_coords:
                missing_coords += 1
                continue

            if d_type == "Disaster" and role == "Recommended figure" and "flood" in combined.lower():
                ev_id = (row.get("event_id") or row.get("id") or "").strip()
                grouped_floods[ev_id].append(row)

    cleaned_events: List[Dict[str, Any]] = []
    for ev_id, rows in grouped_floods.items():
        first = rows[0]
        lats = [float(r["latitude"]) for r in rows]
        lons = [float(r["longitude"]) for r in rows]
        center_lat = round(sum(lats) / len(lats), 6)
        center_lon = round(sum(lons) / len(lons), 6)
        total_figures = sum(int(float(r.get("figure") or 0)) for r in rows)
        locations = sorted({(r.get("locations_name") or "").strip() for r in rows if r.get("locations_name")})
        sources = sorted({(r.get("sources") or "").strip() for r in rows if r.get("sources")})
        start_d = min((r.get("event_start_date") or r.get("displacement_start_date") or "2026-01-01") for r in rows)
        end_d = max((r.get("displacement_end_date") or r.get("displacement_date") or start_d) for r in rows)

        cleaned_events.append(
            {
                "source_event_id": ev_id,
                "name": (first.get("event_name") or f"IDMC Flood Event {ev_id}").strip(),
                "hazard_type": "flood",
                "combined_type": (first.get("combined_type") or "Flood").strip(),
                "latitude": center_lat,
                "longitude": center_lon,
                "area_of_interest": _make_bbox_polygon(center_lat, center_lon),
                "started_at": f"{start_d}T00:00:00Z",
                "observed_at": f"{end_d}T00:00:00Z",
                "reported_displacement_figure": total_figures,
                "record_count": len(rows),
                "locations": locations,
                "sources": sources,
                "data_mode": "external",
                "source_name": "IDMC IDU Export (datasets/raw/ind_idmc_idu_events.csv)",
                "limitations": [
                    "IDMC displacement figures reflect reported evacuations/damaged-home estimates, not direct flood-risk labels.",
                    "Bounding AOI box is a synthetic +/-0.08 deg buffer around the reported ADM1/ADM2 centroid, not a mapped flood polygon.",
                ],
            }
        )

    cleaned_events.sort(key=lambda e: e["observed_at"], reverse=True)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    out_json = PROCESSED_DIR / "india_flood_events.json"
    out_json.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "source_file": "datasets/raw/ind_idmc_idu_events.csv",
                "filter_rule": "displacement_type == 'Disaster' AND role == 'Recommended figure' AND 'flood' in combined_type",
                "event_count": len(cleaned_events),
                "events": cleaned_events,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    out_csv = PROCESSED_DIR / "india_flood_events.csv"
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "source_event_id",
                "name",
                "latitude",
                "longitude",
                "started_at",
                "observed_at",
                "reported_displacement_figure",
                "record_count",
                "locations",
                "sources",
            ],
        )
        writer.writeheader()
        for ev in cleaned_events:
            writer.writerow(
                {
                    "source_event_id": ev["source_event_id"],
                    "name": ev["name"],
                    "latitude": ev["latitude"],
                    "longitude": ev["longitude"],
                    "started_at": ev["started_at"],
                    "observed_at": ev["observed_at"],
                    "reported_displacement_figure": ev["reported_displacement_figure"],
                    "record_count": ev["record_count"],
                    "locations": "; ".join(ev["locations"]),
                    "sources": "; ".join(ev["sources"]),
                }
            )

    report_md = REPORTS_DIR / "idmc_data_quality_report.md"
    report_lines = [
        "# IDMC India Displacement Events — Data Quality Report",
        "",
        f"- **Source file (unmodified):** `datasets/raw/ind_idmc_idu_events.csv`",
        f"- **Generated at (UTC):** `{datetime.now(timezone.utc).isoformat()}`",
        f"- **Total raw rows:** `{total_rows}`",
        f"- **Displacement date span:** `{min_date}` to `{max_date}`",
        f"- **Rows missing valid WGS84 coordinates:** `{missing_coords}`",
        "",
        "## Breakdown by Displacement Type",
        *[f"- `{k}`: `{v}`" for k, v in type_counts.most_common()],
        "",
        "## Breakdown by Figure Role",
        *[f"- `{k}`: `{v}`" for k, v in role_counts.most_common()],
        "",
        "## Breakdown by Combined Hazard/Event Type",
        *[f"- `{k}`: `{v}`" for k, v in subtype_counts.most_common()],
        "",
        "## Processed Flood Event Summary",
        f"- **Distinct Disaster Flood Events (`Recommended figure` only):** `{len(cleaned_events)}`",
        f"- **Outputs:** `datasets/processed/india_flood_events.json` and `datasets/processed/india_flood_events.csv`",
        "",
        "## Methodological Limitations",
        "- `Triangulation` rows are excluded from event totals to avoid double-counting against `Recommended figure` rows.",
        "- Coordinates in IDMC exports are administrative centroids (ADM1/ADM2/ADM3), not flood inundation boundaries.",
        "- Per `datasets/README.md`, reported displacement counts must **not** be treated as direct flood-risk ML labels without paired hazard/exposure ground truth.",
    ]
    report_md.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"Processed {total_rows} rows -> {len(cleaned_events)} distinct flood events.")


if __name__ == "__main__":
    main()
