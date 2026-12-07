"""Phase 1 schema: auth, events, evidence, analysis, impact/risk/priority, cost optimisation, audit.

Revision ID: 20261206_0002
Revises: 20261206_0001
Create Date: 2026-12-06
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.db.types import GeoJSONGeometry, JSONType, UUIDType

revision: str = "20261206_0002"
down_revision: Union[str, None] = "20261206_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "roles",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("name", sa.String(40), nullable=False, unique=True),
        sa.Column("description", sa.String(255), nullable=True),
    )

    op.create_table(
        "user_roles",
        sa.Column("user_id", UUIDType(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_id", UUIDType(), sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    )

    op.create_table(
        "events",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("hazard_type", sa.String(40), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("area_of_interest", GeoJSONGeometry("GEOMETRY", 4326), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("limitations", JSONType(), nullable=True),
        sa.Column("created_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "hazard_type IN ('flood', 'cyclone', 'earthquake', 'landslide', 'wildfire')",
            name="ck_events_valid_hazard_type",
        ),
        sa.CheckConstraint("status IN ('draft', 'active', 'contained', 'closed', 'archived')", name="ck_events_valid_event_status"),
        sa.CheckConstraint("data_mode IN ('demo', 'uploaded', 'external', 'operational')", name="ck_events_valid_event_data_mode"),
    )
    op.create_index("ix_events_status_started", "events", ["status", "started_at"])

    op.create_table(
        "data_sources",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("provider", sa.String(120), nullable=False),
        sa.Column("dataset_name", sa.String(200), nullable=False),
        sa.Column("licence", sa.String(120), nullable=False),
        sa.Column("coverage", sa.String(200), nullable=True),
        sa.Column("resolution", sa.String(80), nullable=True),
        sa.Column("update_cadence", sa.String(80), nullable=True),
        sa.Column("configured_state", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "reference_layers",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source_id", UUIDType(), sa.ForeignKey("data_sources.id"), nullable=True),
        sa.Column("layer_type", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("valid_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("geometry", GeoJSONGeometry("GEOMETRY", 4326), nullable=False),
        sa.Column("properties", JSONType(), nullable=False),
        sa.Column("raster_uri", sa.String(500), nullable=True),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("licence", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "layer_type IN ('population_grid', 'admin_boundary', 'critical_facility', 'road_network')",
            name="ck_reference_layers_valid_ref_layer_type",
        ),
    )
    op.create_index("ix_ref_layers_event_type", "reference_layers", ["event_id", "layer_type"])

    op.create_table(
        "evidence_assets",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_uri", sa.String(500), nullable=False),
        sa.Column("footprint", GeoJSONGeometry("GEOMETRY", 4326), nullable=True),
        sa.Column("crs", sa.String(40), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("licence", sa.String(120), nullable=True),
        sa.Column("upload_status", sa.String(30), nullable=False),
        sa.Column("created_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evidence_event_created", "evidence_assets", ["event_id", "created_at"])

    op.create_table(
        "model_registry",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("version", sa.String(60), nullable=False),
        sa.Column("task", sa.String(60), nullable=False),
        sa.Column("artifact_hash", sa.String(128), nullable=True),
        sa.Column("artifact_uri", sa.String(500), nullable=True),
        sa.Column("training_data_ref", sa.String(255), nullable=True),
        sa.Column("preprocessing", JSONType(), nullable=True),
        sa.Column("labels", JSONType(), nullable=True),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("limitations", JSONType(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", "version", name="uq_model_name_version"),
    )

    op.create_table(
        "model_evaluations",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("model_id", UUIDType(), sa.ForeignKey("model_registry.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_split", sa.String(120), nullable=False),
        sa.Column("metrics", JSONType(), nullable=False),
        sa.Column("geography_breakdown", JSONType(), nullable=True),
        sa.Column("calibration", JSONType(), nullable=True),
        sa.Column("evaluator", sa.String(120), nullable=False),
        sa.Column("report_uri", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "analysis_jobs",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(60), nullable=False),
        sa.Column("evidence_asset_ids", JSONType(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("capability", sa.String(40), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("model_version", sa.String(80), nullable=True),
        sa.Column("options", JSONType(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'unavailable')",
            name="ck_analysis_jobs_valid_job_status",
        ),
    )
    op.create_index("ix_analysis_jobs_event_status", "analysis_jobs", ["event_id", "status"])

    op.create_table(
        "affected_areas",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_job_id", UUIDType(), sa.ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("geometry", GeoJSONGeometry("GEOMETRY", 4326), nullable=False),
        sa.Column("area_class", sa.String(60), nullable=False),
        sa.Column("severity_level", sa.Float(), nullable=True),
        sa.Column("access_isolation_score", sa.Float(), nullable=True),
        sa.Column("area_m2", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("review_status", sa.String(30), nullable=False),
        sa.Column("is_original_model_output", sa.Boolean(), nullable=False),
        sa.Column("parent_area_id", UUIDType(), sa.ForeignKey("affected_areas.id"), nullable=True),
        sa.Column("reviewed_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("model_version", sa.String(80), nullable=True),
        sa.Column("limitations", JSONType(), nullable=True),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "review_status IN ('proposed', 'accepted', 'rejected', 'edited')",
            name="ck_affected_areas_valid_area_review_status",
        ),
    )
    op.create_index("ix_affected_areas_event_review", "affected_areas", ["event_id", "review_status"])

    op.create_table(
        "damage_observations",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("geometry", GeoJSONGeometry("GEOMETRY", 4326), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("severity", sa.String(40), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("evidence_ids", JSONType(), nullable=False),
        sa.Column("model_version", sa.String(80), nullable=False),
        sa.Column("review_state", sa.String(30), nullable=False),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "impact_assessments",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("area_id", UUIDType(), sa.ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("population_estimate", sa.Integer(), nullable=True),
        sa.Column("facility_counts", JSONType(), nullable=True),
        sa.Column("calculation_method", sa.String(120), nullable=False),
        sa.Column("reference_date", sa.String(60), nullable=True),
        sa.Column("spatial_resolution", sa.String(80), nullable=True),
        sa.Column("coverage", sa.Float(), nullable=False),
        sa.Column("limitations", JSONType(), nullable=False),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_impact_event_area", "impact_assessments", ["event_id", "area_id"])

    op.create_table(
        "risk_estimates",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("area_id", UUIDType(), sa.ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=True),
        sa.Column("geometry", GeoJSONGeometry("GEOMETRY", 4326), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("horizon_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("horizon_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("factors", JSONType(), nullable=False),
        sa.Column("model_version", sa.String(80), nullable=False),
        sa.Column("input_freshness_summary", JSONType(), nullable=False),
        sa.Column("limitations", JSONType(), nullable=False),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_risk_event_area", "risk_estimates", ["event_id", "area_id"])

    op.create_table(
        "priority_assessments",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("area_id", UUIDType(), sa.ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("method_version", sa.String(60), nullable=False),
        sa.Column("components", JSONType(), nullable=False),
        sa.Column("coverage", sa.Float(), nullable=False),
        sa.Column("limitations", JSONType(), nullable=False),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_overridden", sa.Boolean(), nullable=False),
        sa.Column("overridden_score", sa.Float(), nullable=True),
        sa.Column("overridden_rank", sa.Integer(), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('scored', 'unscored')", name="ck_priority_assessments_valid_priority_status"),
    )
    op.create_index("ix_priority_event_area", "priority_assessments", ["event_id", "area_id"])

    op.create_table(
        "priority_overrides",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("assessment_id", UUIDType(), sa.ForeignKey("priority_assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_score", sa.Float(), nullable=True),
        sa.Column("new_score", sa.Float(), nullable=True),
        sa.Column("previous_rank", sa.Integer(), nullable=True),
        sa.Column("new_rank", sa.Integer(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("actor_id", UUIDType(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "resource_types",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("unit", sa.String(40), nullable=False),
        sa.Column("category", sa.String(60), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("default_unit_cost", sa.Float(), nullable=True),
        sa.Column("is_integer_unit", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "depots",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False, unique=True),
        sa.Column("geometry", GeoJSONGeometry("POINT", 4326), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("capacity_metadata", JSONType(), nullable=False),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "inventory",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("depot_id", UUIDType(), sa.ForeignKey("depots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_type_id", UUIDType(), sa.ForeignKey("resource_types.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("reserved_quantity", sa.Float(), nullable=False),
        sa.Column("unit_cost", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("depot_id", "resource_type_id", name="uq_inventory_depot_resource"),
        sa.CheckConstraint("quantity >= 0", name="ck_inventory_qty_nonneg"),
        sa.CheckConstraint("reserved_quantity >= 0 AND reserved_quantity <= quantity", name="ck_inventory_reserved_bounds"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_inventory_cost_nonneg"),
    )

    op.create_table(
        "demands",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("area_id", UUIDType(), sa.ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_type_id", UUIDType(), sa.ForeignKey("resource_types.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_quantity", sa.Float(), nullable=False),
        sa.Column("priority_weight", sa.Float(), nullable=False),
        sa.Column("assumptions", sa.Text(), nullable=True),
        sa.Column("entered_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("requested_quantity >= 0", name="ck_demand_nonneg"),
    )

    op.create_table(
        "optimisation_runs",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scenario_name", sa.String(160), nullable=False),
        sa.Column("algorithm", sa.String(60), nullable=False),
        sa.Column("solver_version", sa.String(80), nullable=False),
        sa.Column("objective", sa.String(200), nullable=False),
        sa.Column("constraints", JSONType(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("solver_status", sa.String(30), nullable=False),
        sa.Column("cost_total", sa.Float(), nullable=False),
        sa.Column("supply_cost_total", sa.Float(), nullable=False),
        sa.Column("transport_cost_total", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("budget", sa.Float(), nullable=True),
        sa.Column("assumptions", JSONType(), nullable=False),
        sa.Column("limitations", JSONType(), nullable=False),
        sa.Column("input_snapshot_hash", sa.String(64), nullable=False),
        sa.Column("is_saved_plan", sa.Boolean(), nullable=False),
        sa.Column("saved_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("created_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "solver_status IN ('optimal', 'feasible', 'infeasible', 'unavailable')",
            name="ck_optimisation_runs_valid_solver_status",
        ),
    )
    op.create_index("ix_opt_runs_event_created", "optimisation_runs", ["event_id", "created_at"])

    op.create_table(
        "allocations",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("run_id", UUIDType(), sa.ForeignKey("optimisation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("depot_id", UUIDType(), sa.ForeignKey("depots.id"), nullable=True),
        sa.Column("area_id", UUIDType(), sa.ForeignKey("affected_areas.id"), nullable=False),
        sa.Column("resource_type_id", UUIDType(), sa.ForeignKey("resource_types.id"), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("unmet_quantity", sa.Float(), nullable=False),
        sa.Column("supply_cost", sa.Float(), nullable=False),
        sa.Column("transport_cost", sa.Float(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
    )

    op.create_table(
        "audit_log",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("actor_id", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("actor_email", sa.String(255), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(80), nullable=False),
        sa.Column("entity_id", sa.String(80), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_id", sa.String(120), nullable=True),
        sa.Column("before_state", JSONType(), nullable=True),
        sa.Column("after_state", JSONType(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
    )
    op.create_index("ix_audit_entity_time", "audit_log", ["entity_type", "entity_id", "timestamp"])

    if op.get_bind().dialect.name == "postgresql":
        for tbl, col in [
            ("events", "area_of_interest"),
            ("reference_layers", "geometry"),
            ("evidence_assets", "footprint"),
            ("affected_areas", "geometry"),
            ("damage_observations", "geometry"),
            ("risk_estimates", "geometry"),
            ("depots", "geometry"),
        ]:
            op.execute(f"CREATE INDEX IF NOT EXISTS ix_{tbl}_{col}_gist ON {tbl} USING GIST ({col})")


def downgrade() -> None:
    for tbl in [
        "audit_log",
        "allocations",
        "optimisation_runs",
        "demands",
        "inventory",
        "depots",
        "resource_types",
        "priority_overrides",
        "priority_assessments",
        "risk_estimates",
        "impact_assessments",
        "damage_observations",
        "affected_areas",
        "analysis_jobs",
        "model_evaluations",
        "model_registry",
        "evidence_assets",
        "reference_layers",
        "data_sources",
        "events",
        "user_roles",
        "roles",
        "users",
    ]:
        op.drop_table(tbl)
