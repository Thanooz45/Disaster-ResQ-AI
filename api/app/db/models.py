"""SQLAlchemy 2.0 ORM models for SDP Phase 1 and Phase 2."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.provenance import utc_now
from app.db.base import Base
from app.db.types import GeoJSONGeometry, JSONType, UUIDType


def _new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    roles: Mapped[List["Role"]] = relationship(secondary="user_roles", back_populates="users", lazy="selectin")


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    users: Mapped[List["User"]] = relationship(secondary="user_roles", back_populates="roles")


class UserRole(Base):
    __tablename__ = "user_roles"

    user_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "hazard_type IN ('flood', 'cyclone', 'earthquake', 'landslide', 'wildfire')",
            name="valid_hazard_type",
        ),
        CheckConstraint("status IN ('draft', 'active', 'contained', 'closed', 'archived')", name="valid_event_status"),
        CheckConstraint("data_mode IN ('demo', 'uploaded', 'external', 'operational')", name="valid_event_data_mode"),
        Index("ix_events_status_started", "status", "started_at"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    hazard_type: Mapped[str] = mapped_column(String(40), default="flood", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False)
    area_of_interest: Mapped[dict] = mapped_column(GeoJSONGeometry("GEOMETRY", 4326), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), default="coordinator_entry", nullable=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    limitations: Mapped[Optional[list]] = mapped_column(JSONType(), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    provider: Mapped[str] = mapped_column(String(120), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(200), nullable=False)
    licence: Mapped[str] = mapped_column(String(120), nullable=False)
    coverage: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    resolution: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    update_cadence: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    configured_state: Mapped[str] = mapped_column(String(40), default="demo", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ReferenceLayer(Base):
    __tablename__ = "reference_layers"
    __table_args__ = (
        CheckConstraint(
            "layer_type IN ('population_grid', 'admin_boundary', 'critical_facility', 'road_network')",
            name="valid_ref_layer_type",
        ),
        Index("ix_ref_layers_event_type", "event_id", "layer_type"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=True)
    source_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("data_sources.id"), nullable=True)
    layer_type: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    valid_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    geometry: Mapped[dict] = mapped_column(GeoJSONGeometry("GEOMETRY", 4326), nullable=False)
    properties: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    raster_uri: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    licence: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class EvidenceAsset(Base):
    __tablename__ = "evidence_assets"
    __table_args__ = (Index("ix_evidence_event_created", "event_id", "created_at"),)

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_uri: Mapped[str] = mapped_column(String(500), nullable=False)
    footprint: Mapped[Optional[dict]] = mapped_column(GeoJSONGeometry("GEOMETRY", 4326), nullable=True)
    crs: Mapped[str] = mapped_column(String(40), default="EPSG:4326", nullable=False)
    captured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    data_mode: Mapped[str] = mapped_column(String(20), default="uploaded", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    licence: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    upload_status: Mapped[str] = mapped_column(String(30), default="ready", nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ModelRegistry(Base):
    __tablename__ = "model_registry"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_model_name_version"),)

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(60), nullable=False)
    task: Mapped[str] = mapped_column(String(60), nullable=False)
    artifact_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    artifact_uri: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    training_data_ref: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    preprocessing: Mapped[Optional[dict]] = mapped_column(JSONType(), nullable=True)
    labels: Mapped[Optional[list]] = mapped_column(JSONType(), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="not_configured", nullable=False)
    limitations: Mapped[Optional[list]] = mapped_column(JSONType(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    model_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("model_registry.id", ondelete="CASCADE"), nullable=False)
    dataset_split: Mapped[str] = mapped_column(String(120), nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONType(), nullable=False)
    geography_breakdown: Mapped[Optional[dict]] = mapped_column(JSONType(), nullable=True)
    calibration: Mapped[Optional[dict]] = mapped_column(JSONType(), nullable=True)
    evaluator: Mapped[str] = mapped_column(String(120), nullable=False)
    report_uri: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'unavailable')",
            name="valid_job_status",
        ),
        Index("ix_analysis_jobs_event_status", "event_id", "status"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    job_type: Mapped[str] = mapped_column(String(60), nullable=False)
    evidence_asset_ids: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="queued", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    capability: Mapped[str] = mapped_column(String(40), default="not_configured", nullable=False)
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    model_version: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    options: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AffectedArea(Base):
    __tablename__ = "affected_areas"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('proposed', 'accepted', 'rejected', 'edited')",
            name="valid_area_review_status",
        ),
        Index("ix_affected_areas_event_review", "event_id", "review_status"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    analysis_job_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    geometry: Mapped[dict] = mapped_column(GeoJSONGeometry("GEOMETRY", 4326), nullable=False)
    area_class: Mapped[str] = mapped_column(String(60), default="flood_extent", nullable=False)
    severity_level: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    access_isolation_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    area_m2: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    review_status: Mapped[str] = mapped_column(String(30), default="proposed", nullable=False)
    is_original_model_output: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    parent_area_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("affected_areas.id"), nullable=True)
    reviewed_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    model_version: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    limitations: Mapped[Optional[list]] = mapped_column(JSONType(), nullable=True)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class DamageObservation(Base):
    __tablename__ = "damage_observations"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    geometry: Mapped[dict] = mapped_column(GeoJSONGeometry("GEOMETRY", 4326), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evidence_ids: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    review_state: Mapped[str] = mapped_column(String(30), default="proposed", nullable=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ImpactAssessment(Base):
    __tablename__ = "impact_assessments"
    __table_args__ = (Index("ix_impact_event_area", "event_id", "area_id"),)

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    area_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=False)
    population_estimate: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    facility_counts: Mapped[Optional[dict]] = mapped_column(JSONType(), nullable=True)
    calculation_method: Mapped[str] = mapped_column(String(120), nullable=False)
    reference_date: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    spatial_resolution: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    coverage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    limitations: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class RiskEstimate(Base):
    __tablename__ = "risk_estimates"
    __table_args__ = (Index("ix_risk_event_area", "event_id", "area_id"),)

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    area_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=True)
    geometry: Mapped[dict] = mapped_column(GeoJSONGeometry("GEOMETRY", 4326), nullable=False)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    horizon_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    horizon_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    factors: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    input_freshness_summary: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    limitations: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PriorityAssessment(Base):
    __tablename__ = "priority_assessments"
    __table_args__ = (
        CheckConstraint("status IN ('scored', 'unscored')", name="valid_priority_status"),
        Index("ix_priority_event_area", "event_id", "area_id"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    area_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=False)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    method_version: Mapped[str] = mapped_column(String(60), default="priority-v1", nullable=False)
    components: Mapped[dict] = mapped_column(JSONType(), nullable=False)
    coverage: Mapped[float] = mapped_column(Float, nullable=False)
    limitations: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), default="priority_engine", nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    is_overridden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    overridden_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    overridden_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    override_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class PriorityOverride(Base):
    __tablename__ = "priority_overrides"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    assessment_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("priority_assessments.id", ondelete="CASCADE"), nullable=False)
    previous_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    new_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    previous_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    new_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ResourceType(Base):
    __tablename__ = "resource_types"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    default_unit_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_integer_unit: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Depot(Base):
    __tablename__ = "depots"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    geometry: Mapped[dict] = mapped_column(GeoJSONGeometry("POINT", 4326), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    capacity_metadata: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), default="demo_registry", nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="current", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("depot_id", "resource_type_id", name="uq_inventory_depot_resource"),
        CheckConstraint("quantity >= 0", name="ck_inventory_qty_nonneg"),
        CheckConstraint("reserved_quantity >= 0 AND reserved_quantity <= quantity", name="ck_inventory_reserved_bounds"),
        CheckConstraint("unit_cost >= 0", name="ck_inventory_cost_nonneg"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    depot_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("depots.id", ondelete="CASCADE"), nullable=False)
    resource_type_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("resource_types.id", ondelete="CASCADE"), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    reserved_quantity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Demand(Base):
    __tablename__ = "demands"
    __table_args__ = (CheckConstraint("requested_quantity >= 0", name="ck_demand_nonneg"),)

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    area_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=False)
    resource_type_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("resource_types.id", ondelete="CASCADE"), nullable=False)
    requested_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    priority_weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    assumptions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    entered_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class OptimisationRun(Base):
    __tablename__ = "optimisation_runs"
    __table_args__ = (
        CheckConstraint(
            "solver_status IN ('optimal', 'feasible', 'infeasible', 'unavailable')",
            name="valid_solver_status",
        ),
        Index("ix_opt_runs_event_created", "event_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    scenario_name: Mapped[str] = mapped_column(String(160), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(60), nullable=False)
    solver_version: Mapped[str] = mapped_column(String(80), nullable=False)
    objective: Mapped[str] = mapped_column(String(200), nullable=False)
    constraints: Mapped[dict] = mapped_column(JSONType(), default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="succeeded", nullable=False)
    solver_status: Mapped[str] = mapped_column(String(30), nullable=False)
    cost_total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    supply_cost_total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    transport_cost_total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    budget: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    assumptions: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    limitations: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    input_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_saved_plan: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    saved_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    saved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Allocation(Base):
    __tablename__ = "allocations"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    run_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("optimisation_runs.id", ondelete="CASCADE"), nullable=False)
    depot_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("depots.id"), nullable=True)
    area_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("affected_areas.id"), nullable=False)
    resource_type_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("resource_types.id"), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    unmet_quantity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    supply_cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    transport_cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# --- Phase 2: Response Coordination ---


class ResponseTeam(Base):
    __tablename__ = "response_teams"
    __table_args__ = (
        CheckConstraint("status IN ('available', 'assigned', 'unavailable', 'offline')", name="valid_team_status"),
        CheckConstraint("capacity >= 1", name="ck_team_capacity_pos"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    callsign: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    capabilities: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    availability_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    availability_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="available", nullable=False)
    base_geometry: Mapped[dict] = mapped_column(GeoJSONGeometry("POINT", 4326), nullable=False)
    contact_ref: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), default="demo_team_registry", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class TeamLocation(Base):
    __tablename__ = "team_locations"
    __table_args__ = (Index("ix_team_locations_team_time", "team_id", "observed_at"),)

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    team_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("response_teams.id", ondelete="CASCADE"), nullable=False)
    geometry: Mapped[dict] = mapped_column(GeoJSONGeometry("POINT", 4326), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="current", nullable=False)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'proposed', 'approved', 'active', 'completed', 'cancelled')", name="valid_task_status"),
        Index("ix_tasks_event_status", "event_id", "status"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    area_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=False)
    task_type: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    required_capability: Mapped[str] = mapped_column(String(80), nullable=False)
    required_people: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class TeamAssignment(Base):
    __tablename__ = "team_assignments"
    __table_args__ = (
        CheckConstraint("status IN ('proposed', 'approved', 'declined', 'active', 'completed')", name="valid_assignment_status"),
        Index("ix_assignments_event_status", "event_id", "status"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    team_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("response_teams.id", ondelete="CASCADE"), nullable=False)
    task_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="proposed", nullable=False)
    approver_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    exclusions_summary: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class RouteRecommendation(Base):
    __tablename__ = "route_recommendations"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('pending_verification', 'verified', 'rejected', 'unavailable')",
            name="valid_route_review_status",
        ),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    assignment_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("team_assignments.id", ondelete="CASCADE"), nullable=False)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    geometry: Mapped[Optional[dict]] = mapped_column(GeoJSONGeometry("GEOMETRY", 4326), nullable=True)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    graph_version: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    distance_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    eta_minutes: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    closures_used: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    caveats: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    review_status: Mapped[str] = mapped_column(String(30), default="pending_verification", nullable=False)
    verified_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'approved', 'sending', 'sent', 'failed', 'cancelled')",
            name="valid_alert_status",
        ),
        Index("ix_alerts_event_status", "event_id", "status"),
    )

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    audience: Mapped[str] = mapped_column(String(120), nullable=False)
    channel: Mapped[str] = mapped_column(String(40), nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="en", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    source_facts: Mapped[list] = mapped_column(JSONType(), default=list, nullable=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    message_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    approver_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AlertDelivery(Base):
    __tablename__ = "alert_deliveries"

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    alert_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False)
    provider: Mapped[str] = mapped_column(String(60), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    result: Mapped[str] = mapped_column(String(60), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    external_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (Index("ix_observations_event_time", "event_id", "observed_at"),)

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    event_id: Mapped[str] = mapped_column(UUIDType(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    observation_type: Mapped[str] = mapped_column(String(60), nullable=False)
    geometry: Mapped[dict] = mapped_column(GeoJSONGeometry("GEOMETRY", 4326), nullable=False)
    value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    freshness: Mapped[str] = mapped_column(String(20), default="current", nullable=False)
    entered_by: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    review_status: Mapped[str] = mapped_column(String(30), default="reviewed", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_entity_time", "entity_type", "entity_id", "timestamp"),)

    id: Mapped[str] = mapped_column(UUIDType(), primary_key=True, default=_new_uuid)
    actor_id: Mapped[Optional[str]] = mapped_column(UUIDType(), ForeignKey("users.id"), nullable=True)
    actor_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(80), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    request_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    before_state: Mapped[Optional[dict]] = mapped_column(JSONType(), nullable=True)
    after_state: Mapped[Optional[dict]] = mapped_column(JSONType(), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
