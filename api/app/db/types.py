"""Cross-dialect SQLAlchemy column types (PostgreSQL/PostGIS + SQLite test compatibility)."""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from geoalchemy2 import Geometry
from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import mapping, shape
from sqlalchemy import JSON, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.types import TypeDecorator


class UUIDType(TypeDecorator):
    """Stores UUID natively on PostgreSQL and as 36-char string on SQLite."""

    impl = String(36)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=False))
        return dialect.type_descriptor(String(36))

    def process_bind_param(self, value: Any, dialect) -> Optional[str]:
        if value is None:
            return None
        return str(uuid.UUID(str(value)))

    def process_result_value(self, value: Any, dialect) -> Optional[str]:
        if value is None:
            return None
        return str(value)


class JSONType(TypeDecorator):
    """Uses JSONB on PostgreSQL and standard JSON on SQLite."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())


class GeoJSONGeometry(TypeDecorator):
    """Stores WGS84 geometry as PostGIS geometry(Geometry, 4326) on PostgreSQL
    and canonical GeoJSON text on SQLite, exposing GeoJSON dicts at Python boundaries.
    """

    impl = Text
    cache_ok = True

    def __init__(self, geometry_type: str = "GEOMETRY", srid: int = 4326) -> None:
        super().__init__()
        self.geometry_type = geometry_type
        self.srid = srid

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(
                Geometry(geometry_type=self.geometry_type, srid=self.srid, spatial_index=False)
            )
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Any, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            geom_dict = json.loads(value)
        else:
            geom_dict = value
        if dialect.name == "postgresql":
            return from_shape(shape(geom_dict), srid=self.srid)
        return json.dumps(geom_dict, separators=(",", ":"))

    def process_result_value(self, value: Any, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            if isinstance(value, dict):
                return value
            return mapping(to_shape(value))
        if isinstance(value, dict):
            return value
        return json.loads(value)
