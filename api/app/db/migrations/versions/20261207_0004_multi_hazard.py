"""Upgrade event hazard types to the supported simulation hazards.

Revision ID: 20261207_0004
Revises: 20261206_0003
Create Date: 2026-12-07
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "20261207_0004"
down_revision: Union[str, None] = "20261206_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE events DROP CONSTRAINT IF EXISTS ck_events_valid_hazard_type")
        op.execute(
            "ALTER TABLE events ADD CONSTRAINT ck_events_valid_hazard_type "
            "CHECK (hazard_type IN ('flood', 'cyclone', 'earthquake', 'landslide', 'wildfire'))"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE events DROP CONSTRAINT IF EXISTS ck_events_valid_hazard_type")
        op.execute(
            "ALTER TABLE events ADD CONSTRAINT ck_events_valid_hazard_type "
            "CHECK (hazard_type IN ('flood'))"
        )
