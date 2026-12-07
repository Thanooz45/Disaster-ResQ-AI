"""Phase 2 schema: response teams, tasks, assignments, route recommendations, alerts, observations.

Revision ID: 20261206_0003
Revises: 20261206_0002
Create Date: 2026-12-06
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.db.types import GeoJSONGeometry, JSONType, UUIDType

revision: str = "20261206_0003"
down_revision: Union[str, None] = "20261206_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "response_teams",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("callsign", sa.String(60), nullable=False, unique=True),
        sa.Column("capabilities", JSONType(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("availability_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("availability_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("base_geometry", GeoJSONGeometry("POINT", 4326), nullable=False),
        sa.Column("contact_ref", sa.String(200), nullable=True),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('available', 'assigned', 'unavailable', 'offline')", name="ck_response_teams_valid_team_status"),
        sa.CheckConstraint("capacity >= 1", name="ck_team_capacity_pos"),
    )

    op.create_table(
        "team_locations",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("team_id", UUIDType(), sa.ForeignKey("response_teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("geometry", GeoJSONGeometry("POINT", 4326), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
    )
    op.create_index("ix_team_locations_team_time", "team_locations", ["team_id", "observed_at"])

    op.create_table(
        "tasks",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("area_id", UUIDType(), sa.ForeignKey("affected_areas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_type", sa.String(80), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("required_capability", sa.String(80), nullable=False),
        sa.Column("required_people", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('open', 'proposed', 'approved', 'active', 'completed', 'cancelled')", name="ck_tasks_valid_task_status"),
    )
    op.create_index("ix_tasks_event_status", "tasks", ["event_id", "status"])

    op.create_table(
        "team_assignments",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", UUIDType(), sa.ForeignKey("response_teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", UUIDType(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("approver_id", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("exclusions_summary", JSONType(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('proposed', 'approved', 'declined', 'active', 'completed')", name="ck_team_assignments_valid_assignment_status"),
    )
    op.create_index("ix_assignments_event_status", "team_assignments", ["event_id", "status"])

    op.create_table(
        "route_recommendations",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("assignment_id", UUIDType(), sa.ForeignKey("team_assignments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("geometry", GeoJSONGeometry("GEOMETRY", 4326), nullable=True),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("graph_version", sa.String(80), nullable=True),
        sa.Column("distance_m", sa.Float(), nullable=True),
        sa.Column("eta_minutes", sa.Float(), nullable=True),
        sa.Column("closures_used", JSONType(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("caveats", JSONType(), nullable=False),
        sa.Column("review_status", sa.String(30), nullable=False),
        sa.Column("verified_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "review_status IN ('pending_verification', 'verified', 'rejected', 'unavailable')",
            name="ck_route_recommendations_valid_route_review_status",
        ),
    )

    op.create_table(
        "alerts",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("audience", sa.String(120), nullable=False),
        sa.Column("channel", sa.String(40), nullable=False),
        sa.Column("language", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source_facts", JSONType(), nullable=False),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("message_hash", sa.String(64), nullable=True),
        sa.Column("created_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approver_id", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'approved', 'sending', 'sent', 'failed', 'cancelled')", name="ck_alerts_valid_alert_status"),
    )
    op.create_index("ix_alerts_event_status", "alerts", ["event_id", "status"])

    op.create_table(
        "alert_deliveries",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("alert_id", UUIDType(), sa.ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(60), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False, unique=True),
        sa.Column("result", sa.String(60), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("external_id", sa.String(120), nullable=True),
    )

    op.create_table(
        "observations",
        sa.Column("id", UUIDType(), primary_key=True),
        sa.Column("event_id", UUIDType(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("observation_type", sa.String(60), nullable=False),
        sa.Column("geometry", GeoJSONGeometry("GEOMETRY", 4326), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(30), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("data_mode", sa.String(20), nullable=False),
        sa.Column("freshness", sa.String(20), nullable=False),
        sa.Column("entered_by", UUIDType(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("review_status", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_observations_event_time", "observations", ["event_id", "observed_at"])

    if op.get_bind().dialect.name == "postgresql":
        for tbl, col in [
            ("response_teams", "base_geometry"),
            ("team_locations", "geometry"),
            ("route_recommendations", "geometry"),
            ("observations", "geometry"),
        ]:
            op.execute(f"CREATE INDEX IF NOT EXISTS ix_{tbl}_{col}_gist ON {tbl} USING GIST ({col})")


def downgrade() -> None:
    for tbl in [
        "observations",
        "alert_deliveries",
        "alerts",
        "route_recommendations",
        "team_assignments",
        "tasks",
        "team_locations",
        "response_teams",
    ]:
        op.drop_table(tbl)
