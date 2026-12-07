"""M0 database foundation: enable PostGIS and UUID extensions.

Revision ID: 20261206_0001
Revises:
Create Date: 2026-12-06
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "20261206_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')


def downgrade() -> None:
    # Keep extensions intact on downgrade to avoid breaking shared DB objects.
    pass
