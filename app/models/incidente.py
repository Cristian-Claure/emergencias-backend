from datetime import datetime
from sqlalchemy import Column, String, ForeignKey, Float, JSON, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid, get_geometry_column

class Incidente(Base):
    __tablename__ = "incidentes"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    local_id = Column(String, nullable=True, index=True)
    cliente_id = Column(GUID, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    vehiculo_id = Column(GUID, ForeignKey("vehiculos.id", ondelete="CASCADE"), nullable=False)
    
    # Emergency GPS location
    latitud = Column(Float, nullable=False)
    longitud = Column(Float, nullable=False)
    
    # PostGIS location field
    ubicacion = get_geometry_column()
    
    descripcion_texto = Column(String, nullable=True)
    
    # State tracking: pendiente | en_proceso | atendido | cancelado
    estado = Column(String, default="pendiente", nullable=False)
    
    # Classification: batería | llanta | choque | motor | incierto | otro
    tipo_problema = Column(String, default="incierto", nullable=False)
    
    # Priority: alta | media | baja
    prioridad = Column(String, default="baja", nullable=False)
    
    # AI confidence (if < 0.6, marked as incierto and skips automatic assignment)
    confianza_ia = Column(Float, default=0.0)
    
    # Assignment nullable foreign keys
    taller_id = Column(GUID, ForeignKey("talleres.id", ondelete="SET NULL"), nullable=True)
    tecnico_id = Column(GUID, ForeignKey("tecnicos.id", ondelete="SET NULL"), nullable=True)
    
    # Structured AI Summary JSON
    resumen_ia = Column(JSON, nullable=True)
    monto_acordado = Column(Float, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    cliente = relationship("Usuario", back_populates="incidentes")
    vehiculo = relationship("Vehiculo", back_populates="incidentes")
    taller = relationship("Taller", back_populates="incidentes")
    tecnico = relationship("Tecnico", back_populates="incidentes")
    evidencias = relationship("Evidencia", back_populates="incidente", cascade="all, delete-orphan")
    estado_logs = relationship("EstadoLog", back_populates="incidente", cascade="all, delete-orphan")
    pagos = relationship("Pago", back_populates="incidente", cascade="all, delete-orphan")

    @property
    def costo_final(self) -> float:
        if self.monto_acordado is not None:
            return self.monto_acordado

        from sqlalchemy import inspect
        try:
            insp = inspect(self)
            # 1. Pago completado o existente (only if loaded)
            if insp and insp.attrs.pagos.loaded and self.pagos:
                for p in self.pagos:
                    if p.estado == "completado":
                        return p.monto_total
                return self.pagos[0].monto_total
        except Exception:
            pass

        try:
            insp = inspect(self)
            # 2. Cotización aceptada (only if loaded)
            if insp and hasattr(insp.attrs, "cotizaciones") and insp.attrs.cotizaciones.loaded and self.cotizaciones:
                for cot in self.cotizaciones:
                    if cot.estado in ["aceptado", "aceptada"]:
                        return cot.monto
        except Exception:
            pass

        # 3. Si tiene taller asignado, calculamos costo usando fórmula telemétrica sugerida
        if self.taller:
            import math
            try:
                lat1, lon1 = self.latitud, self.longitud
                lat2, lon2 = self.taller.latitud, self.taller.longitud
                
                # Haversine distance
                R = 6371.0  # km
                phi1 = math.radians(lat1)
                phi2 = math.radians(lat2)
                delta_phi = math.radians(lat2 - lat1)
                delta_lambda = math.radians(lon2 - lon1)
                a = math.sin(delta_phi / 2.0)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0)**2
                c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
                dist_km = round(R * c, 1) or 1.5
                
                base_mobilization = 50 if dist_km <= 3 else 50 + math.ceil((dist_km - 3) * 10)
                
                prob = (self.tipo_problema or "incierto").lower()
                if prob == "llanta":
                    prob_cost = 80
                elif prob in ["batería", "bateria"]:
                    prob_cost = 100
                elif prob == "motor":
                    prob_cost = 250
                elif prob == "choque":
                    prob_cost = 400
                else:
                    prob_cost = 120
                    
                return float(base_mobilization + prob_cost)
            except Exception:
                return 150.0

        return 150.0

from sqlalchemy import event
from app.models.base import set_geometry_point

@event.listens_for(Incidente, "before_insert")
@event.listens_for(Incidente, "before_update")
def set_incidente_geometry(mapper, connection, target):
    target.ubicacion = set_geometry_point(target.latitud, target.longitud)


