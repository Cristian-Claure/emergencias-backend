import asyncio
import os
import sys
from sqlalchemy import delete, update

# Add parent dir to path if needed to find app modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_maker
from app.models.incidente import Incidente
from app.models.evidencia import Evidencia
from app.models.estado_log import EstadoLog
from app.models.pago import Pago
from app.models.cotizacion import Cotizacion
from app.models.review import Review
from app.models.sync_log import SyncLog
from app.models.tecnico import Tecnico
from app.models.taller import Taller

async def clean_db():
    database_url = os.environ.get("DATABASE_URL")
    print(f"Iniciando limpieza de base de datos...")
    print(f"DATABASE_URL en uso: {database_url}")
    
    async with async_session_maker() as db:
        try:
            # 1. Eliminar datos transaccionales (emergencias e historial)
            print("Eliminando historial de logs de estado...")
            await db.execute(delete(EstadoLog))
            
            print("Eliminando evidencias multimedia...")
            await db.execute(delete(Evidencia))
            
            print("Eliminando registros de pagos...")
            await db.execute(delete(Pago))
            
            print("Eliminando cotizaciones de talleres...")
            await db.execute(delete(Cotizacion))
            
            print("Eliminando reviews/calificaciones...")
            await db.execute(delete(Review))
            
            print("Eliminando logs de sincronización offline...")
            await db.execute(delete(SyncLog))
            
            print("Eliminando incidentes/emergencias...")
            await db.execute(delete(Incidente))

            # 2. Resetear disponibilidad de técnicos a True
            print("Reseteando estado de todos los técnicos a DISPONIBLE...")
            await db.execute(update(Tecnico).values(disponible=True))
            
            # 3. Resetear estado de todos los talleres a ACTIVO
            print("Reseteando estado de todos los talleres a ACTIVO...")
            await db.execute(update(Taller).values(activo=True))

            await db.commit()
            print("==========================================================")
            print("✔ LIMPIEZA COMPLETADA CON ÉXITO")
            print("Se mantuvieron intactos los usuarios, vehículos, talleres y técnicos.")
            print("==========================================================")
        except Exception as e:
            await db.rollback()
            print(f"❌ ERROR CRÍTICO durante la limpieza: {e}")
            sys.exit(1)

if __name__ == "__main__":
    asyncio.run(clean_db())
