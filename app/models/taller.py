from sqlalchemy import Column, String, Float, Boolean, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid, get_geometry_column

class Taller(Base):
    __tablename__ = "talleres"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    nombre = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    telefono = Column(String, nullable=False)
    direccion = Column(String, nullable=False)
    
    # Coordinates (accessible on any database)
    latitud = Column(Float, nullable=False)
    longitud = Column(Float, nullable=False)
    
    # Conditional PostGIS Geometry Point
    ubicacion = get_geometry_column()
    
    # Specialties stored as JSON array ["batería", "llanta", "motor", "choque", "remolque"]
    especialidades = Column(JSON, default=list, nullable=False)
    
    comision_porcentaje = Column(Float, default=10.0)
    activo = Column(Boolean, default=True)
    rating = Column(Float, default=5.0)

    # Relationships
    tecnicos = relationship("Tecnico", back_populates="taller", cascade="all, delete-orphan")
    incidentes = relationship("Incidente", back_populates="taller")

from sqlalchemy import event
from app.models.base import set_geometry_point

@event.listens_for(Taller, "before_insert")
@event.listens_for(Taller, "before_update")
def set_taller_geometry(mapper, connection, target):
    target.ubicacion = set_geometry_point(target.latitud, target.longitud)

