"""Optional building damage detection interface (xBD / xView2 taxonomy, honest not_configured boundary)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

DAMAGE_CLASSES = {
    0: "no-damage",
    1: "minor-damage",
    2: "major-damage",
    3: "destroyed",
}


@dataclass
class DamageDetectionResult:
    status: str  # succeeded | unavailable
    capability: str  # available | demo | not_configured
    message: str
    model_version: Optional[str]
    observations: List[Dict[str, Any]]
    limitations: List[str]


def verify_damage_manifest(model_path: str) -> Optional[Dict[str, Any]]:
    """Verify `<model_path>.manifest.json` exists, has held-out evaluation, and matches SHA-256."""
    weights = Path(model_path)
    manifest = Path(f"{model_path}.manifest.json")
    if not weights.is_file() or not manifest.is_file():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        expected_hash = data.get("sha256")
        if not expected_hash or not data.get("evaluated_on"):
            return None
        actual_hash = hashlib.sha256(weights.read_bytes()).hexdigest()
        if actual_hash != expected_hash:
            return None
        return data
    except Exception:
        return None


def check_damage_capability(model_path: Optional[str]) -> Dict[str, Any]:
    """Never fabricate building damage labels without paired imagery and an evaluated model."""
    if model_path and Path(model_path).is_file():
        manifest = verify_damage_manifest(model_path)
        if manifest:
            return {
                "state": "available",
                "model_version": str(manifest.get("version", "xview2-verified")),
                "note": "Verified xBD/xView2 damage model manifest present.",
            }
        return {
            "state": "not_configured",
            "model_version": None,
            "note": "Artifact present but paired pre/post evaluation manifest (.manifest.json) not verified.",
        }
    return {
        "state": "not_configured",
        "model_version": None,
        "note": "Damage detection requires paired pre/post imagery (xBD) and a labelled evaluated model.",
    }


def run_damage_detection(
    *,
    event_aoi: Dict[str, Any],
    evidence_ids: List[str],
    model_path: Optional[str],
    allow_demo_fallback: bool = False,
) -> DamageDetectionResult:
    """Run building damage detection if verified xView2 weights exist; else unavailable or labelled demo."""
    if model_path and Path(model_path).is_file():
        manifest = verify_damage_manifest(model_path)
        if not manifest:
            return DamageDetectionResult(
                status="unavailable",
                capability="not_configured",
                message="Damage model artifact found, but verified .manifest.json is missing or hash mismatch.",
                model_version=None,
                observations=[],
                limitations=["Supply a verified .manifest.json with sha256 and xBD held-out F1 metrics."],
            )
        return DamageDetectionResult(
            status="unavailable",
            capability="not_configured",
            message="Verified weights loaded; paired pre/post raster imagery is required for inference.",
            model_version=str(manifest.get("version", "xview2-verified")),
            observations=[],
            limitations=["Upload paired pre- and post-disaster imagery matching xView2 preprocessing."],
        )

    if allow_demo_fallback:
        from shapely.geometry import mapping, shape

        c = shape(event_aoi).centroid
        return DamageDetectionResult(
            status="succeeded",
            capability="demo",
            message="Synthetic demo building-damage fixture generated (no evaluated xView2 weights configured).",
            model_version="xview2-demo-fixture-v1",
            observations=[
                {
                    "geometry": mapping(c),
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
        limitations=["Download xBD imagery, train/evaluate xView2_baseline, and set DAMAGE_MODEL_PATH."],
    )
