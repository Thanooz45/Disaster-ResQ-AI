# Project datasets

This directory holds data inputs and generated model artifacts for the SDP disaster decision-support project.

## Layout

- `raw/` — original, unmodified source files.
- `processed/` — reproducible cleaned or transformed datasets. Keep scripts and metadata with derived data.
- `imagery/` — satellite or aerial imagery and segmentation labels, organized by source and event.
- `models/` — trained model weights and accompanying model cards/evaluation reports.
- `reports/` — data quality, training, and evaluation reports.

## Current source

`raw/ind_idmc_idu_events.csv` is an India IDMC IDU displacement-events export (923 rows, 36 columns; displacement dates from 2025-01-02 through 2026-11-05 in this copy). Preserve this file as the downloaded source and record the download date, source URL, and licence here when known.

The export reports displacement outcomes and event metadata. It does not provide paired, time-aligned hazard measurements, exposure features, or verified local risk labels. It is useful for data exploration and for designing an outcome dataset, but it is not sufficient by itself to train or validate the project's operational risk prediction model. Do not treat displacement counts as direct flood-risk labels: reporting coverage, evacuation policy, and duplicate/triangulation records affect those counts.

The project currently uses the documented deterministic `risk-baseline-v1`; no trained model should be advertised as configured until it has suitable inputs, event/time-aware held-out evaluation, and a model card. The CSV is not training data for the flood segmentation model, which needs georeferenced imagery and reviewed segmentation masks.

## Handling

- Keep raw source files unchanged; place transformations in `processed/` and document the script and assumptions.
- Split evaluation by event and time to reduce leakage between records from the same event.
- Keep credentials, personal data, and unlicensed imagery out of this directory.
- Store model weights with checksums, training-data references, preprocessing details, evaluation metrics, and known limitations.
