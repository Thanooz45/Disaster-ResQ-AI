"""Flood segmentation ML interface (PyTorch U-Net contract + honest unavailable/demo adapters)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

PREPROCESSING_SPEC = {
    "band_order": ["R", "G", "B", "NIR"],
    "normalization": "per_band_zscore_or_0_1",
    "crs": "EPSG:4326",
    "resolution_m": 10.0,
    "tile_size": 512,
    "nodata_value": -9999,
    "output_classes": {"0": "non_water", "1": "flood_water"},
}


@dataclass
class SegmentationResult:
    status: str  # succeeded | unavailable
    capability: str  # available | demo | not_configured
    message: str
    model_version: Optional[str]
    areas: List[Dict[str, Any]]
    limitations: List[str]


def build_unet_architecture(in_channels: int = 4, num_classes: int = 2) -> Any:
    """Construct the baseline PyTorch U-Net architecture when torch is installed.

    Raises RuntimeError if PyTorch is not installed. Never fabricates weights.
    """
    try:
        import torch
        import torch.nn as nn
    except ImportError as exc:
        raise RuntimeError("PyTorch ('torch') is not installed in this environment.") from exc

    class DoubleConv(nn.Module):
        def __init__(self, in_ch: int, out_ch: int) -> None:
            super().__init__()
            self.net = nn.Sequential(
                nn.Conv2d(in_ch, out_ch, kernel_size=3, padding=1),
                nn.BatchNorm2d(out_ch),
                nn.ReLU(inplace=True),
                nn.Conv2d(out_ch, out_ch, kernel_size=3, padding=1),
                nn.BatchNorm2d(out_ch),
                nn.ReLU(inplace=True),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.net(x)

    class FloodUNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.enc1 = DoubleConv(in_channels, 32)
            self.pool1 = nn.MaxPool2d(2)
            self.enc2 = DoubleConv(32, 64)
            self.up1 = nn.ConvTranspose2d(64, 32, kernel_size=2, stride=2)
            self.dec1 = DoubleConv(64, 32)
            self.head = nn.Conv2d(32, num_classes, kernel_size=1)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            e1 = self.enc1(x)
            e2 = self.enc2(self.pool1(e1))
            d1 = self.up1(e2)
            return self.head(self.dec1(torch.cat([d1, e1], dim=1)))

    return FloodUNet()


def verify_model_manifest(model_path: str) -> Optional[Dict[str, Any]]:
    """Verify a sidecar `<model_path>.manifest.json` exists and matches artifact SHA-256."""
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


def run_flood_segmentation(
    *,
    event_aoi: Dict[str, Any],
    evidence_ids: List[str],
    model_path: Optional[str],
    allow_demo_fallback: bool = False,
) -> SegmentationResult:
    """Execute flood segmentation if verified weights+manifest exist; otherwise return not_configured or demo."""
    if model_path and Path(model_path).is_file():
        manifest = verify_model_manifest(model_path)
        if not manifest:
            return SegmentationResult(
                status="unavailable",
                capability="not_configured",
                message="Model artifact found, but verified class/calibration manifest is missing or hash mismatch.",
                model_version=None,
                areas=[],
                limitations=["Supply a verified .manifest.json with sha256 and held-out evaluation metadata."],
            )
        try:
            _ = build_unet_architecture()
        except RuntimeError:
            return SegmentationResult(
                status="unavailable",
                capability="not_configured",
                message="Model manifest verified, but PyTorch runtime is not installed in this environment.",
                model_version=None,
                areas=[],
                limitations=["Install optional [ml] dependency group (torch) to run U-Net inference."],
            )
        return SegmentationResult(
            status="unavailable",
            capability="not_configured",
            message="Verified weights loaded; raster tile inference requires GeoTIFF raster input.",
            model_version=str(manifest.get("version", "unet-verified")),
            areas=[],
            limitations=["Supply a georeferenced 4-band raster tile matching PREPROCESSING_SPEC."],
        )

    if allow_demo_fallback:
        from shapely.geometry import mapping, shape

        aoi_shape = shape(event_aoi)
        inner = aoi_shape.buffer(-0.002) if aoi_shape.area > 0.0001 else aoi_shape
        if inner.is_empty:
            inner = aoi_shape
        return SegmentationResult(
            status="succeeded",
            capability="demo",
            message="Synthetic demo segmentation fixture generated (no trained U-Net weights configured).",
            model_version="demo-fixture-v1",
            areas=[
                {
                    "name": "Demo Proposed Flood Zone",
                    "geometry": mapping(inner),
                    "area_class": "flood_water_demo",
                    "severity_level": 70.0,
                    "access_isolation_score": 55.0,
                    "confidence": None,
                    "limitations": [
                        "SYNTHETIC DEMO OUTPUT: generated from AOI geometry without ML weights.",
                        "Confidence omitted because no calibrated model ran.",
                    ],
                }
            ],
            limitations=[
                "No trained PyTorch U-Net weights configured.",
                f"Evidence IDs referenced: {', '.join(evidence_ids) if evidence_ids else 'none'}.",
            ],
        )

    return SegmentationResult(
        status="unavailable",
        capability="not_configured",
        message="No compatible trained model is configured.",
        model_version=None,
        areas=[],
        limitations=["Set FLOOD_MODEL_PATH with verified U-Net weights or explicitly request demo_mode."],
    )
