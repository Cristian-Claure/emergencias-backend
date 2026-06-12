import asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.database import async_session_maker, Base, engine
from app.core.security import get_password_hash
from app.models.tenant import Tenant
from app.models.usuario import Usuario
from app.models.vehiculo import Vehiculo
from app.models.taller import Taller
from app.models.tecnico import Tecnico

# Import other models so SQLAlchemy metadata is aware of all tables to drop and recreate
from app.models.incidente import Incidente
from app.models.evidencia import Evidencia
from app.models.estado_log import EstadoLog
from app.models.pago import Pago
from app.models.cotizacion import Cotizacion
from app.models.review import Review
from app.models.sync_log import SyncLog

async def seed_data(drop: bool = True):
    print("Iniciando la siembra completa de Tenants, Usuarios, Vehículos, Talleres y Técnicos...")
    
    if drop:
        print("Borrando TODAS las tablas existentes...")
        async with engine.begin() as conn:
            if "postgresql" in str(engine.url):
                from sqlalchemy import text
                try:
                    await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
                except Exception as e:
                    print(f"Advertencia al habilitar PostGIS en semilla: {e}")
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        print("Tablas recreadas limpias.")
        
    async with async_session_maker() as db:
        # Hasheo de contraseñas por defecto
        h_cliente = get_password_hash("cliente")
        h_taller = get_password_hash("taller")
        h_admin = get_password_hash("admin")
        
        # 1. Definición de Inquilinos (4 Tenants)
        tenants_data = [
            ("auxilio-norte", "Auxilio Norte"),
            ("mecanicos-express", "Mecánicos Express"),
            ("gruas-urgentes", "Grúas Urgentes"),
            ("auxilio-sud", "Auxilio Sud")
        ]
        
        for tenant_id, tenant_nombre in tenants_data:
            res_t = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
            if not res_t.scalar_one_or_none():
                print(f"Sembrando Tenant: {tenant_nombre} ({tenant_id})...")
                db.add(Tenant(id=tenant_id, nombre=tenant_nombre))
        
        await db.commit()

        # Helper structure for easy user registration per tenant
        data_structure = {
            "auxilio-norte": {
                "clients": [
                    {"nombre": "Juan Pérez", "email": "cliente@cliente.com", "telefono": "+59178012345", "vehiculo": {"marca": "Toyota", "modelo": "Hilux", "año": "2022", "placa": "4567-XYZ", "color": "Blanco"}},
                    {"nombre": "María Delgado", "email": "cliente2@cliente.com", "telefono": "+59178054321", "vehiculo": {"marca": "Suzuki", "modelo": "Swift", "año": "2020", "placa": "1234-ABC", "color": "Rojo"}}
                ],
                "admin": {"nombre": "Admin Auxilio Norte", "email": "admin@admin.com", "telefono": "+59170011223"},
                "workshops": [
                    {
                        "nombre": "Taller Central SCZ", "email": "taller@taller.com", "telefono": "+59133445566",
                        "direccion": "Av. Cristo Redentor, 3er anillo", "latitud": -17.7833, "longitud": -63.1821,
                        "especialidades": ["motor", "frenos", "batería", "llanta"],
                        "techs": ["Carlos Mamani", "Pedro López"]
                    },
                    {
                        "nombre": "Taller Rápido Express", "email": "taller2@taller.com", "telefono": "+59133445577",
                        "direccion": "Av. Banzer, 4to anillo", "latitud": -17.7650, "longitud": -63.1950,
                        "especialidades": ["remolque", "motor", "llanta"],
                        "techs": ["Miguel Rojas", "José Flores"]
                    }
                ]
            },
            "mecanicos-express": {
                "clients": [
                    {"nombre": "Luis Fernández", "email": "cliente_me@cliente.com", "telefono": "+59176543210", "vehiculo": {"marca": "Kia", "modelo": "Sportage", "año": "2023", "placa": "9876-WRN", "color": "Azul"}},
                    {"nombre": "Patricia Sosa", "email": "cliente2_me@cliente.com", "telefono": "+59176543211", "vehiculo": {"marca": "Hyundai", "modelo": "Tucson", "año": "2021", "placa": "7890-DEF", "color": "Plateado"}}
                ],
                "admin": {"nombre": "Admin Express", "email": "admin_me@admin.com", "telefono": "+59170099001"},
                "workshops": [
                    {
                        "nombre": "Talleres Express Warnes", "email": "taller_me@taller.com", "telefono": "+59170099002",
                        "direccion": "Carretera al Norte, Warnes", "latitud": -17.6253, "longitud": -63.1511,
                        "especialidades": ["remolque", "motor", "llanta"],
                        "techs": ["Pedro Rocha", "Gabriel Añez"]
                    },
                    {
                        "nombre": "Mecánica Equipetrol", "email": "taller2_me@taller.com", "telefono": "+59170099003",
                        "direccion": "Av. San Martín, Equipetrol", "latitud": -17.7612, "longitud": -63.1932,
                        "especialidades": ["batería", "llanta", "motor"],
                        "techs": ["Roberto Vaca", "Samuel Rojas"]
                    }
                ]
            },
            "gruas-urgentes": {
                "clients": [
                    {"nombre": "Andrés Justiniano", "email": "cliente_gu@cliente.com", "telefono": "+59178912345", "vehiculo": {"marca": "Mitsubishi", "modelo": "L200", "año": "2021", "placa": "3456-KDA", "color": "Gris"}},
                    {"nombre": "Alejandra Roca", "email": "cliente2_gu@cliente.com", "telefono": "+59178954321", "vehiculo": {"marca": "Nissan", "modelo": "Frontier", "año": "2019", "placa": "2345-LPD", "color": "Negro"}}
                ],
                "admin": {"nombre": "Admin Grúas Urgentes", "email": "admin_gu@admin.com", "telefono": "+59170022334"},
                "workshops": [
                    {
                        "nombre": "Grúas Remolques del Oriente", "email": "taller_gu@taller.com", "telefono": "+59133990011",
                        "direccion": "Av. Busch, 2do anillo", "latitud": -17.7912, "longitud": -63.1951,
                        "especialidades": ["remolque", "choque"],
                        "techs": ["Marcos Suárez", "David Ortiz"]
                    },
                    {
                        "nombre": "Asistencia Grúas Urgentes", "email": "taller2_gu@taller.com", "telefono": "+59133990022",
                        "direccion": "Radial 26, 3er anillo", "latitud": -17.7711, "longitud": -63.1689,
                        "especialidades": ["remolque", "choque", "batería"],
                        "techs": ["Oscar Pinto", "José Salvatierra"]
                    }
                ]
            },
            "auxilio-sud": {
                "clients": [
                    {"nombre": "Fernando Torrico", "email": "cliente_as@cliente.com", "telefono": "+59175099884", "vehiculo": {"marca": "Chevrolet", "modelo": "Tracker", "año": "2021", "placa": "8765-CCC", "color": "Dorado"}},
                    {"nombre": "Claudia Méndez", "email": "cliente2_as@cliente.com", "telefono": "+59175099885", "vehiculo": {"marca": "Suzuki", "modelo": "Grand Vitara", "año": "2019", "placa": "3022-LPN", "color": "Plateado"}}
                ],
                "admin": {"nombre": "Admin Auxilio Sud", "email": "admin_as@admin.com", "telefono": "+59170055667"},
                "workshops": [
                    {
                        "nombre": "Taller Sur Plan Tres Mil", "email": "taller_as@taller.com", "telefono": "+59133887711",
                        "direccion": "Av. Principal Plan Tres Mil", "latitud": -17.8304, "longitud": -63.1412,
                        "especialidades": ["motor", "llanta", "batería"],
                        "techs": ["Hugo Banzer", "Alejandro Torrico"]
                    },
                    {
                        "nombre": "Servicios Automotrices Santos Dumont", "email": "taller2_as@taller.com", "telefono": "+59133887722",
                        "direccion": "Av. Santos Dumont, 4to anillo", "latitud": -17.8223, "longitud": -63.1889,
                        "especialidades": ["frenos", "batería", "llanta"],
                        "techs": ["Julio Castro", "Daniel Ribera"]
                    }
                ]
            }
        }

        # Iterar sobre la estructura para crear los registros
        for tenant_id, tenant_info in data_structure.items():
            print(f"Sembrando registros para Tenant: {tenant_id}...")
            
            # A. Crear Admin
            admin_data = tenant_info["admin"]
            res_admin = await db.execute(select(Usuario).where(Usuario.email == admin_data["email"]))
            if not res_admin.scalar_one_or_none():
                db.add(Usuario(
                    nombre=admin_data["nombre"],
                    email=admin_data["email"],
                    telefono=admin_data["telefono"],
                    password_hash=h_admin,
                    tipo="admin",
                    tenant_id=tenant_id
                ))
            
            # B. Crear Clientes y sus Vehículos
            for client_data in tenant_info["clients"]:
                res_c = await db.execute(select(Usuario).where(Usuario.email == client_data["email"]))
                client_user = res_c.scalar_one_or_none()
                
                if not client_user:
                    client_user = Usuario(
                        nombre=client_data["nombre"],
                        email=client_data["email"],
                        telefono=client_data["telefono"],
                        password_hash=h_cliente,
                        tipo="cliente",
                        tenant_id=tenant_id
                    )
                    db.add(client_user)
                    await db.commit()
                    await db.refresh(client_user)
                
                # Crear vehículo para el cliente
                v_data = client_data["vehiculo"]
                res_v = await db.execute(select(Vehiculo).where(Vehiculo.placa == v_data["placa"]))
                if not res_v.scalar_one_or_none():
                    db.add(Vehiculo(
                        usuario_id=client_user.id,
                        marca=v_data["marca"],
                        modelo=v_data["modelo"],
                        año=v_data["año"],
                        placa=v_data["placa"],
                        color=v_data["color"],
                        tenant_id=tenant_id
                    ))
            
            # C. Crear Talleres y sus Técnicos
            for ws_data in tenant_info["workshops"]:
                res_ws_user = await db.execute(select(Usuario).where(Usuario.email == ws_data["email"]))
                ws_user = res_ws_user.scalar_one_or_none()
                
                if not ws_user:
                    ws_user = Usuario(
                        nombre=ws_data["nombre"],
                        email=ws_data["email"],
                        telefono=ws_data["telefono"],
                        password_hash=h_taller,
                        tipo="taller",
                        tenant_id=tenant_id
                    )
                    db.add(ws_user)
                    await db.commit()
                    await db.refresh(ws_user)
                
                # Crear perfil de taller
                res_taller = await db.execute(select(Taller).where(Taller.id == ws_user.id))
                taller_profile = res_taller.scalar_one_or_none()
                if not taller_profile:
                    taller_profile = Taller(
                        id=ws_user.id,
                        nombre=ws_data["nombre"],
                        email=ws_data["email"],
                        telefono=ws_data["telefono"],
                        direccion=ws_data["direccion"],
                        latitud=ws_data["latitud"],
                        longitud=ws_data["longitud"],
                        especialidades=ws_data["especialidades"],
                        comision_porcentaje=10.0,
                        activo=True,
                        rating=4.5,
                        tenant_id=tenant_id
                    )
                    db.add(taller_profile)
                    await db.commit()
                    await db.refresh(taller_profile)
                
                # Crear técnicos para el taller
                for tech_name in ws_data["techs"]:
                    # check if technician with same name and workshop already exists
                    res_tech = await db.execute(select(Tecnico).where(
                        Tecnico.taller_id == taller_profile.id,
                        Tecnico.nombre == tech_name
                    ))
                    if not res_tech.scalar_one_or_none():
                        db.add(Tecnico(
                            taller_id=taller_profile.id,
                            nombre=tech_name,
                            telefono="+59170000000", # default telephone number
                            disponible=True,
                            latitud=ws_data["latitud"],
                            longitud=ws_data["longitud"],
                            tenant_id=tenant_id
                        ))
            
            await db.commit()
            
    print("✅ Base de datos sembrada con éxito.")
    print("   -> Creados 4 Tenants (auxilio-norte, mecanicos-express, gruas-urgentes, auxilio-sud)")
    print("   -> Creados Clientes, Vehículos, Talleres y Técnicos en Santa Cruz de la Sierra.")
    print("   -> CERO Incidentes, Emergencias, Pagos, Cotizaciones o Reseñas.")

if __name__ == "__main__":
    asyncio.run(seed_data())
