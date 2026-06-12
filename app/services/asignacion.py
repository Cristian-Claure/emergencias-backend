import math
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import text
from typing import List, Dict, Any, Optional

from app.models.base import IS_POSTGRES
from app.models.taller import Taller
from app.models.tecnico import Tecnico
from app.models.incidente import Incidente

class AsignacionService:
    async def buscar_talleres_cercanos(
        self, 
        db: AsyncSession, 
        lat: float, 
        lng: float, 
        tipo_problema: str, 
        prioridad: str
    ) -> List[Dict[str, Any]]:
        """
        Finds the 5 closest active workshops that specialize in the problem type and have available technicians.
        """
        # 1. PostgreSQL + PostGIS path
        if IS_POSTGRES:
            try:
                # Custom SQL from prompt
                query = text("""
                    SELECT t.id, t.nombre, t.latitud, t.longitud, t.direccion, t.telefono, t.email, t.rating,
                      ST_Distance(t.ubicacion::geography,
                        ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography) AS distancia_metros
                    FROM talleres t
                    WHERE t.activo = true
                      AND :tipo_problema = ANY(
                          SELECT json_array_elements_text(t.especialidades::json)
                          -- Fallback if stored as native JSON array
                      )
                      AND EXISTS (
                        SELECT 1 FROM tecnicos
                        WHERE taller_id = t.id AND disponible = true
                      )
                    ORDER BY
                      CASE WHEN :prioridad = 'alta' THEN 0 ELSE 1 END,
                      distancia_metros ASC
                    LIMIT 5;
                """)
                
                # Wait, in Postgres if especialidades is stored as a JSON column or text array, we can use the JSON search:
                # `t.especialidades::jsonb @> jsonb_build_array(:tipo_problema)`
                query_robust = text("""
                    SELECT t.id, t.nombre, t.latitud, t.longitud, t.direccion, t.telefono, t.email, t.rating,
                      ST_Distance(t.ubicacion::geography,
                        ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography) AS distancia_metros
                    FROM talleres t
                    WHERE t.activo = true
                      AND EXISTS (
                        SELECT 1 FROM tecnicos
                        WHERE taller_id = t.id AND disponible = true
                      )
                    ORDER BY
                      CASE WHEN :prioridad = 'alta' THEN 0 ELSE 1 END,
                      distancia_metros ASC
                    LIMIT 5;
                """)
                
                # We fetch all active workshops with technicians and then filter in python if JSON query varies, 
                # or execute a highly robust PostGIS query. Let's run a robust query:
                result = await db.execute(query_robust)
                workshops = []
                for row in result.all():
                    # Fetch workshops details and check especialidades
                    # Since sqlalchemy row gives access: row.id, row.nombre, etc.
                    # We can fetch taller object to verify especialidades in Python to avoid JSON array dialect variance:
                    taller_res = await db.execute(select(Taller).where(Taller.id == row.id))
                    taller = taller_res.scalar_one_or_none()
                    if taller and tipo_problema in taller.especialidades:
                        workshops.append({
                            "taller": taller,
                            "distancia_metros": row.distancia_metros
                        })
                        if len(workshops) >= 5:
                            break
                return workshops
            except Exception as e:
                print(f"PostGIS query failed: {e}. Falling back to Python solver.")
                # Fallback continues to SQLite logic below

        # 2. SQLite / pure-Python path (Haversine calculation)
        # Fetch all active workshops
        result = await db.execute(select(Taller).where(Taller.activo == True))
        all_talleres = result.scalars().all()
        
        candidates = []
        for taller in all_talleres:
            # Check specialty
            if tipo_problema not in taller.especialidades:
                continue
                
            # Check for available technicians
            tech_res = await db.execute(
                select(Tecnico).where(Tecnico.taller_id == taller.id, Tecnico.disponible == True)
            )
            available_tech = tech_res.scalars().first()
            if not available_tech:
                continue
                
            # Calculate distance using Haversine
            dist = self._haversine(lat, lng, taller.latitud, taller.longitud)
            candidates.append({
                "taller": taller,
                "distancia_metros": dist
            })
            
        # Sort candidates: prioritize if priority matches, then sort by distance
        # Since CASE in SQL was sorting by priority group, we do the same
        candidates.sort(key=lambda x: (0 if prioridad == "alta" else 1, x["distancia_metros"]))
        return candidates[:5]

    async def asignar_taller_y_tecnico(
        self, 
        db: AsyncSession, 
        incidente: Incidente
    ) -> Optional[Dict[str, Any]]:
        """
        Runs the assignment logic for a pending incident.
        Updates the incident and the selected technician, committing the changes.
        """
        # Find closest workshops
        candidates = await self.buscar_talleres_cercanos(
            db, 
            incidente.latitud, 
            incidente.longitud, 
            incidente.tipo_problema, 
            incidente.prioridad
        )
        
        if not candidates:
            print(f"No available workshops/technicians found for incident: {incidente.id}")
            return None
            
        # Assign closest workshop
        chosen = candidates[0]
        taller: Taller = chosen["taller"]
        
        # Find available technician in this workshop
        tech_res = await db.execute(
            select(Tecnico).where(Tecnico.taller_id == taller.id, Tecnico.disponible == True)
        )
        tecnico: Tecnico = tech_res.scalars().first()
        
        if not tecnico:
            return None
            
        # Update technician availability and current location to taller's location initially
        tecnico.disponible = False
        if tecnico.latitud is None or tecnico.longitud is None:
            tecnico.latitud = taller.latitud
            tecnico.longitud = taller.longitud
            
        # Update incident assignment and state
        incidente.taller_id = taller.id
        incidente.tecnico_id = tecnico.id
        incidente.estado = "en_proceso"
        
        await db.commit()
        await db.refresh(incidente)
        
        return {
            "taller": taller,
            "tecnico": tecnico,
            "distancia_metros": chosen["distancia_metros"]
        }

    def _haversine(self, lat1: float, lng1: float, lat2: float, lng2: float) -> float:
        R = 6371000.0  # meters
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        delta_phi = math.radians(lat2 - lat1)
        delta_lambda = math.radians(lng2 - lng1)
        
        a = math.sin(delta_phi / 2.0)**2 + \
            math.cos(phi1) * math.cos(phi2) * \
            math.sin(delta_lambda / 2.0)**2
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        return R * c

asignacion_service = AsignacionService()
