"""Optional xBD paired-image building damage inference."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DAMAGE_CLASSES = {
    0: "no-damage",
    1: "minor-damage",
    2: "major-damage",
    3: "destroyed",
}
DAMAGE_MANIFEST_TASK = "xbd_building_damage_instance_segmentation"
DAMAGE_MODEL_FORMAT = "torchscript"
DAMAGE_INPUT_CONTRACT = {
    "bands": ["R", "G", "B"],
    "pair_order": ["pre", "post"],
    "normalization": "uint8_0_1",
}
DAMAGE_OUTPUT_CONTRACT = "instance_masks"


@dataclass
class DamageDetectionResult:
    status: str  # succeeded | unavailable
    capability: str  # available | demo | not_configured
    message: str
    model_version: Optional[str]
    observations: List[Dict[str, Any]]
    limitations: List[str]


class DamageInferenceError(RuntimeError):
    """Raised when an artifact or input violates the documented inference contract."""


def _valid_manifest(data: Dict[str, Any]) -> bool:
    version = data.get("version")
    if not isinstance(version, str) or not version.strip():
        return False
    if data.get("task") != DAMAGE_MANIFEST_TASK or data.get("format") != DAMAGE_MODEL_FORMAT:
        return False
    if data.get("labels") != list(DAMAGE_CLASSES.values()) or data.get("input") != DAMAGE_INPUT_CONTRACT:
        return False
    output = data.get("output")
    if not isinstance(output, dict) or output.get("type") != DAMAGE_OUTPUT_CONTRACT:
        return False
    for key in ("score_threshold", "mask_threshold"):
        value = output.get(key)
        if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            return False

    evaluation = data.get("evaluation")
    if not isinstance(evaluation, dict):
        return False
    if str(evaluation.get("dataset", "")).lower() not in {"xbd", "xview2"}:
        return False
    if str(evaluation.get("split", "")).lower() not in {"test", "held_out", "holdout"}:
        return False
    sample_count = evaluation.get("sample_count")
    if not isinstance(sample_count, int) or sample_count < 1:
        return False
    if evaluation.get("labelled") is not True:
        return False
    metrics = evaluation.get("metrics")
    if not isinstance(metrics, dict):
        return False
    metric_names = {"macro_f1", *DAMAGE_CLASSES.values()}
    if set(metrics) != metric_names:
        return False
    return all(
        isinstance(value, (int, float)) and math.isfinite(value) and 0 <= value <= 1
        for value in metrics.values()
    )


def verify_damage_manifest(model_path: str) -> Optional[Dict[str, Any]]:
    """Verify artifact SHA-256 and the required labelled xBD held-out evaluation contract."""
    weights = Path(model_path)
    manifest = Path(f"{model_path}.manifest.json")
    if not weights.is_file() or not manifest.is_file():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not _valid_manifest(data):
        return None

    expected_hash = data.get("sha256")
    if not isinstance(expected_hash, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", expected_hash):
        return None
    digest = hashlib.sha256()
    try:
        with weights.open("rb") as artifact:
            for chunk in iter(lambda: artifact.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return None
    if digest.hexdigest().lower() != expected_hash.lower():
        return None
    return data


def _ml_runtime_ready() -> bool:
    try:
        return all(importlib.util.find_spec(module) is not None for module in ("torch", "rasterio", "numpy"))
    except (ImportError, ModuleNotFoundError):
        return False


def check_damage_capability(model_path: Optional[str]) -> Dict[str, Any]:
    """Report ready only when a verified model, evaluation manifest, and inference runtime exist."""
    if not model_path or not Path(model_path).is_file():
        return {
            "state": "not_configured",
            "model_version": None,
            "note": "Set DAMAGE_MODEL_PATH to a TorchScript xBD detector and provide its verified labelled held-out evaluation manifest.",
        }

    manifest = verify_damage_manifest(model_path)
    if manifest is None:
        return {
            "state": "not_configured",
            "model_version": None,
            "note": "Damage artifact or xBD labelled held-out evaluation manifest failed verification.",
        }
    if not _ml_runtime_ready():
        return {
            "state": "not_configured",
            "model_version": str(manifest["version"]),
            "note": "Install the optional ML dependencies (PyTorch, Rasterio, NumPy) to run paired GeoTIFF inference.",
        }
    return {
        "state": "available",
        "model_version": str(manifest["version"]),
        "note": "Verified xBD model, paired-image contract, and labelled held-out evaluation manifest are configured.",
    }


def _infer_damage_observations(
    *,
    event_aoi: Dict[str, Any],
    paired_image_paths: Tuple[str, str],
    model_path: str,
    manifest: Dict[str, Any],
) -> List[Dict[str, Any]]:
    try:
        import numpy as np
        import rasterio
        import torch
        from rasterio.features import shapes
        from rasterio.warp import transform_geom
        from shapely.geometry import mapping, shape
        from shapely.ops import unary_union
    except ImportError as exc:
        raise DamageInferenceError(
            "Install the optional ML dependencies (PyTorch, Rasterio, NumPy) before running damage inference."
        ) from exc

    pre_path, post_path = (Path(path) for path in paired_image_paths)
    try:
        with rasterio.open(pre_path) as pre_dataset, rasterio.open(post_path) as post_dataset:
            if pre_dataset.crs is None or post_dataset.crs is None:
                raise DamageInferenceError("Both paired GeoTIFFs must declare a CRS.")
            if (
                pre_dataset.count < 3
                or post_dataset.count < 3
                or any(dtype != "uint8" for dtype in pre_dataset.dtypes[:3])
                or any(dtype != "uint8" for dtype in post_dataset.dtypes[:3])
            ):
                raise DamageInferenceError("Both paired GeoTIFFs must contain at least three 8-bit RGB bands.")
            if (
                pre_dataset.width != post_dataset.width
                or pre_dataset.height != post_dataset.height
                or pre_dataset.crs != post_dataset.crs
                or pre_dataset.transform != post_dataset.transform
            ):
                raise DamageInferenceError("Pre- and post-event GeoTIFFs must have matching grids and CRS.")

            pre_image = pre_dataset.read([1, 2, 3]).astype(np.float32) / 255.0
            post_image = post_dataset.read([1, 2, 3]).astype(np.float32) / 255.0
            valid_pixels = (pre_dataset.dataset_mask() > 0) & (post_dataset.dataset_mask() > 0)
            transform = pre_dataset.transform
            source_crs = pre_dataset.crs
    except (OSError, rasterio.errors.RasterioError) as exc:
        raise DamageInferenceError(f"Unable to read paired GeoTIFFs: {exc}") from exc

    model_input = np.concatenate((pre_image, post_image), axis=0)[None, ...]
    model = torch.jit.load(model_path, map_location="cpu")
    model.eval()
    with torch.inference_mode():
        prediction = model(torch.from_numpy(model_input))

    if not isinstance(prediction, tuple) or len(prediction) != 3:
        raise DamageInferenceError(
            "TorchScript model must return (masks, labels, scores) for the documented instance-mask contract."
        )
    if any(not isinstance(value, torch.Tensor) for value in prediction):
        raise DamageInferenceError("TorchScript model outputs must all be tensors.")
    masks, labels, scores = (value.detach().cpu().numpy() for value in prediction)
    if masks.ndim != 4 or labels.ndim != 2 or scores.ndim != 2:
        raise DamageInferenceError("Model outputs must have shapes [1,N,H,W], [1,N], and [1,N].")
    if masks.shape[0] != 1 or labels.shape[0] != 1 or scores.shape[0] != 1:
        raise DamageInferenceError("Model output batch dimension must be exactly one.")
    if masks.shape[1] != labels.shape[1] or labels.shape != scores.shape:
        raise DamageInferenceError("Model masks, labels, and scores must contain the same number of instances.")
    if (
        masks.shape[2:] != valid_pixels.shape
        or masks.shape[1] > 10000
        or not np.isfinite(masks).all()
        or not np.isfinite(labels).all()
        or not np.isfinite(scores).all()
        or (masks < 0).any()
        or (masks > 1).any()
        or (scores < 0).any()
        or (scores > 1).any()
        or not np.equal(labels, np.rint(labels)).all()
    ):
        raise DamageInferenceError("Model returned invalid dimensions or values outside the prediction contract.")

    output_contract = manifest["output"]
    score_threshold = float(output_contract["score_threshold"])
    mask_threshold = float(output_contract["mask_threshold"])
    event_geometry = shape(event_aoi)
    observations: List[Dict[str, Any]] = []

    for index, (class_id, confidence) in enumerate(zip(labels[0], scores[0])):
        damage_class = int(class_id)
        score = float(confidence)
        if damage_class not in DAMAGE_CLASSES or score < score_threshold:
            continue
        binary_mask = (masks[0, index] >= mask_threshold) & valid_pixels
        if not binary_mask.any():
            continue

        polygon_geometries = [
            shape(geometry)
            for geometry, value in shapes(binary_mask.astype(np.uint8), mask=binary_mask, transform=transform)
            if value == 1
        ]
        if not polygon_geometries:
            continue
        image_geometry = mapping(unary_union(polygon_geometries))
        if source_crs.to_epsg() != 4326:
            image_geometry = transform_geom(source_crs, "EPSG:4326", image_geometry)
        geometry = shape(image_geometry).intersection(event_geometry)
        if geometry.is_empty:
            continue
        observations.append(
            {
                "geometry": mapping(geometry),
                "category": "building_damage",
                "severity": DAMAGE_CLASSES[damage_class],
                "confidence": score,
                "limitations": [
                    "Model output is a candidate observation and requires analyst review.",
                    "Detection quality is bounded by the paired imagery and the model's xBD held-out evaluation.",
                ],
            }
        )
    return observations


def run_damage_detection(
    *,
    event_aoi: Dict[str, Any],
    evidence_ids: List[str],
    model_path: Optional[str],
    allow_demo_fallback: bool = False,
    paired_image_paths: Optional[Tuple[str, str]] = None,
    force_demo: bool = False,
) -> DamageDetectionResult:
    """Run a verified TorchScript xBD model on matched pre/post GeoTIFFs."""
    if force_demo:
        model_path = None

    if model_path and Path(model_path).is_file():
        manifest = verify_damage_manifest(model_path)
        if manifest is None:
            return DamageDetectionResult(
                status="unavailable",
                capability="not_configured",
                message="Damage artifact or labelled xBD evaluation manifest failed verification.",
                model_version=None,
                observations=[],
                limitations=["Provide a SHA-256-matched TorchScript artifact and complete held-out evaluation manifest."],
            )
        if paired_image_paths is None:
            return DamageDetectionResult(
                status="unavailable",
                capability="available",
                message="Select a pre-event and post-event GeoTIFF pair with matching grids and UTC capture times.",
                model_version=str(manifest["version"]),
                observations=[],
                limitations=["Damage detection requires paired imagery from before and after the event."],
            )
        try:
            observations = _infer_damage_observations(
                event_aoi=event_aoi,
                paired_image_paths=paired_image_paths,
                model_path=model_path,
                manifest=manifest,
            )
        except (DamageInferenceError, OSError, RuntimeError, ValueError) as exc:
            return DamageDetectionResult(
                status="unavailable",
                capability="not_configured",
                message=str(exc),
                model_version=str(manifest["version"]),
                observations=[],
                limitations=["Check the paired GeoTIFFs, optional ML dependencies, and TorchScript model contract."],
            )
        return DamageDetectionResult(
            status="succeeded",
            capability="available",
            message=f"Damage inference completed; {len(observations)} candidate feature(s) require analyst review.",
            model_version=str(manifest["version"]),
            observations=observations,
            limitations=["Predictions are candidates, not verified damage assessments."],
        )

    if allow_demo_fallback:
        from shapely.geometry import mapping, shape

        centroid = shape(event_aoi).centroid
        return DamageDetectionResult(
            status="succeeded",
            capability="demo",
            message="Synthetic demo building-damage fixture generated (no paired imagery or evaluated xBD model ran).",
            model_version="xview2-demo-fixture-v1",
            observations=[
                {
                    "geometry": mapping(centroid),
                    "category": "residential_structure_demo",
                    "severity": "major-damage",
                    "confidence": None,
                    "limitations": [
                        "SYNTHETIC DEMO OUTPUT: no pre/post satellite imagery or trained xBD model ran.",
                        "Confidence omitted because no calibrated model ran.",
                    ],
                }
            ],
            limitations=[
                "No evaluated xBD/xView2 weights configured.",
                f"Evidence IDs referenced: {', '.join(evidence_ids) if evidence_ids else 'none'}.",
            ],
        )

    return DamageDetectionResult(
        status="unavailable",
        capability="not_configured",
        message="No compatible evaluated damage-detection model is configured.",
        model_version=None,
        observations=[],
        limitations=["Set DAMAGE_MODEL_PATH to a verified TorchScript model and supply paired xBD-compatible GeoTIFFs."],
    )
