import uuid
from sqlalchemy import Column, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.types import TypeDecorator, CHAR
from app.core.config import settings

# Check if using postgres
IS_POSTGRES = "postgresql" in settings.DATABASE_URL

def get_uuid():
    return str(uuid.uuid4())

# Robust UUID field that works on both SQLite and PostgreSQL
class GUID(TypeDecorator):
    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            return dialect.type_descriptor(PG_UUID(as_uuid=False))
        else:
            return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        elif dialect.name == 'postgresql':
            return str(value)
        else:
            if not isinstance(value, str):
                return str(value)
            return value

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        return str(value)

# Conditionally imports and defines Geometry column
def get_geometry_column():
    if IS_POSTGRES:
        try:
            from geoalchemy2 import Geometry
            return Column(Geometry(geometry_type='POINT', srid=4326), nullable=True)
        except ImportError:
            return Column(String, nullable=True)
    else:
        return Column(String, nullable=True)

def set_geometry_point(lat: float, lng: float):
    if lat is None or lng is None:
        return None
    if IS_POSTGRES:
        try:
            from geoalchemy2.elements import WKTElement
            return WKTElement(f"POINT({lng} {lat})", srid=4326)
        except ImportError:
            return f"POINT({lng} {lat})"
    else:
        return f"POINT({lng} {lat})"
