# Model Weights & Evaluation Manifests

Place trained, evaluated model artifacts here (git-ignored) along with a matching `<weights>.manifest.json` file before configuring `FLOOD_MODEL_PATH` or `DAMAGE_MODEL_PATH` in `.env`.

## Flood Segmentation (`FLOOD_MODEL_PATH`)

- Source dataset: `datasets/imagery/Sen1Floods11` (requires downloading `gs://sen1floods11/`)
- Expected preprocessing: 4 bands (`R, G, B, NIR`), `512x512`, `EPSG:4326` (`api/app/ml/segmentation.py`)
- Required manifest (`<weights>.manifest.json`):
  ```json
  {
    "version": "unet-sen1floods11-v1",
    "sha256": "<sha256-of-weights-file>",
    "evaluated_on": "Sen1Floods11 test split (held-out events)",
    "metrics": { "iou": 0.0, "f1": 0.0 }
  }
  ```

## Building Damage Detection (`DAMAGE_MODEL_PATH`)

- Source dataset: xBD (`https://xview2.org/download`, EULA) + `datasets/imagery/xView2_baseline`
- Taxonomy: `0: no-damage`, `1: minor-damage`, `2: major-damage`, `3: destroyed` (`api/app/ml/damage.py`)
- Required manifest (`<weights>.manifest.json`):
  ```json
  {
    "version": "xview2-baseline-v1",
    "sha256": "<sha256-of-weights-file>",
    "evaluated_on": "xBD holdout split",
    "metrics": { "xview2_f1": 0.0 }
  }
  ```
