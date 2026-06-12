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

async def seed_alternative_data(drop: bool = True):
    print("Iniciando la siembra ALTERNATIVA de Tenants, Usuarios, Vehículos, Talleres y Técnicos...")
    
    if drop:
        print("Borrando TODAS las tablas existentes para un ambiente alternativo limpio...")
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
        # Default password hashes
        h_cliente = get_password_hash("cliente")
        h_taller = get_password_hash("taller")
        h_admin = get_password_hash("admin")
        
        # 1. New completely different Tenants
        tenants_data = [
            ("patrulla-vial", "Patrulla Vial 24/7"),
            ("clinica-del-auto", "Clínica del Auto"),
            ("vip-road-assist", "VIP Road Assist"),
            ("scz-asistencia", "SCZ Asistencia Integrada")
        ]
        
        for tenant_id, tenant_nombre in tenants_data:
            res_t = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
            if not res_t.scalar_one_or_none():
                print(f"Sembrando Tenant Alternativo: {tenant_nombre} ({tenant_id})...")
                db.add(Tenant(id=tenant_id, nombre=tenant_nombre))
        
        await db.commit()

        # Helper structure for registering distinct data
        data_structure = {
            "patrulla-vial": {
                "clients": [
                    {"nombre": "Sebastián Mendoza", "email": "cliente_pv@cliente.com", "telefono": "+59172033445", "vehiculo": {"marca": "Ford", "modelo": "Ranger", "año": "2023", "placa": "9988-ABC", "color": "Rojo metalizado"}},
                    {"nombre": "Luciana Justiniano", "email": "cliente2_pv@cliente.com", "telefono": "+59172055667", "vehiculo": {"marca": "Mazda", "modelo": "CX-5", "año": "2021", "placa": "7766-XYZ", "color": "Negro Perlado"}}
                ],
                "admin": {"nombre": "Admin Patrulla Vial", "email": "admin_pv@admin.com", "telefono": "+59171099887"},
                "workshops": [
                    {
                        "nombre": "Taller Escudería Montero", "email": "taller_pv@taller.com", "telefono": "+59139221144",
                        "direccion": "Carretera Norte Km 48, Montero", "latitud": -17.3450, "longitud": -63.2550,
                        "especialidades": ["motor", "frenos", "remolque"],
                        "techs": ["Thiago Villarroel", "Ricardo Castedo"]
                    },
                    {
                        "nombre": "Centro Técnico Lubricantes del Oriente", "email": "taller2_pv@taller.com", "telefono": "+59139221155",
                        "direccion": "Av. Virgen de Cotoca, 2do anillo", "latitud": -17.7810, "longitud": -63.1650,
                        "especialidades": ["batería", "llanta", "electrico"],
                        "techs": ["Enzo Salvatierra", "Andrés Baldivieso"]
                    }
                ]
            },
            "clinica-del-auto": {
                "clients": [
                    {"nombre": "Thiago Roca", "email": "cliente_ca@cliente.com", "telefono": "+59173044556", "vehiculo": {"marca": "Honda", "modelo": "Civic", "año": "2022", "placa": "6655-DEF", "color": "Gris Metálico"}},
                    {"nombre": "Mariana Flores", "email": "cliente2_ca@cliente.com", "telefono": "+59173066778", "vehiculo": {"marca": "Jeep", "modelo": "Renegade", "año": "2020", "placa": "5544-GHI", "color": "Verde Oliva"}}
                ],
                "admin": {"nombre": "Admin Clínica del Auto", "email": "admin_ca@admin.com", "telefono": "+59171077665"},
                "workshops": [
                    {
                        "nombre": "Clínica del Automóvil Norte", "email": "taller_ca@taller.com", "telefono": "+59133499221",
                        "direccion": "Av. Beni entre 4to y 5to anillo", "latitud": -17.7511, "longitud": -63.1750,
                        "especialidades": ["motor", "frenos", "batería", "llanta"],
                        "techs": ["Mateo Ortiz", "Camilo Vaca"]
                    },
                    {
                        "nombre": "Mecánica Integral Alemana", "email": "taller2_ca@taller.com", "telefono": "+59133499222",
                        "direccion": "Radial 19, 3er anillo", "latitud": -17.7950, "longitud": -63.2080,
                        "especialidades": ["electrico", "frenos", "motor"],
                        "techs": ["Rodrigo Siles", "Samuel Hurtado"]
                    }
                ]
            },
            "vip-road-assist": {
                "clients": [
                    {"nombre": "Alejandro Barberí", "email": "cliente_vip@cliente.com", "telefono": "+59175066771", "vehiculo": {"marca": "BMW", "modelo": "X5", "año": "2024", "placa": "1122-VIP", "color": "Blanco Polar"}},
                    {"nombre": "Camila Soria", "email": "cliente2_vip@cliente.com", "telefono": "+59175088992", "vehiculo": {"marca": "Audi", "modelo": "A4", "año": "2023", "placa": "3344-LUX", "color": "Azul Cobalto"}}
                ],
                "admin": {"nombre": "Admin VIP Road Assist", "email": "admin_vip@admin.com", "telefono": "+59171055443"},
                "workshops": [
                    {
                        "nombre": "VIP Motors & Detailing", "email": "taller_vip@taller.com", "telefono": "+59133422118",
                        "direccion": "Av. San Martín, Calle 8 Equipetrol", "latitud": -17.7625, "longitud": -63.1945,
                        "especialidades": ["motor", "electrico", "batería"],
                        "techs": ["Walter White", "Jesse Pinkman"]
                    },
                    {
                        "nombre": "Scuderia Premium Santa Cruz", "email": "taller2_vip@taller.com", "telefono": "+59133422119",
                        "direccion": "Av. Roca y Coronado, 4to Anillo", "latitud": -17.7970, "longitud": -63.2120,
                        "especialidades": ["remolque", "choque", "frenos"],
                        "techs": ["Dominic Toretto", "Brian O'Conner"]
                    }
                ]
            },
            "scz-asistencia": {
                "clients": [
                    {"nombre": "René Velasquez", "email": "cliente_scz@cliente.com", "telefono": "+59176011223", "vehiculo": {"marca": "Toyota", "modelo": "Corolla", "año": "2018", "placa": "8877-KDL", "color": "Plateado"}},
                    {"nombre": "Gaby Justiniano", "email": "cliente2_scz@cliente.com", "telefono": "+59176033445", "vehiculo": {"marca": "Nissan", "modelo": "Sentra", "año": "2019", "placa": "4433-PLD", "color": "Blanco"}}
                ],
                "admin": {"nombre": "Admin SCZ Asistencia", "email": "admin_scz@admin.com", "telefono": "+59171011223"},
                "workshops": [
                    {
                        "nombre": "Taller Multimarca El Palmar", "email": "taller_scz@taller.com", "telefono": "+59133644111",
                        "direccion": "Carretera a La Guardia Km 9", "latitud": -17.8450, "longitud": -63.2280,
                        "especialidades": ["motor", "llanta", "remolque"],
                        "techs": ["Juan Carlos Salvatierra", "Pedro Vaca"]
                    },
                    {
                        "nombre": "Auto-Servicios Radial 17.5", "email": "taller2_scz@taller.com", "telefono": "+59133644112",
                        "direccion": "Radial 17.5, 5to anillo", "latitud": -17.8210, "longitud": -63.2220,
                        "especialidades": ["frenos", "batería", "llanta"],
                        "techs": ["Lucas Melgar", "Sebastián Prado"]
                    }
                ]
            }
        }

        # Seed records for each alternative tenant
        for tenant_id, tenant_info in data_structure.items():
            print(f"Sembrando registros alternativos para Tenant: {tenant_id}...")
            
            # A. Create Tenant Admin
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
            
            # B. Create Clients and their vehicles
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
                
                # Create vehicle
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
            
            # C. Create Workshops and technicians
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
                
                # Create workshop profile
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
                        rating=4.8, # Premium rating
                        tenant_id=tenant_id
                    )
                    db.add(taller_profile)
                    await db.commit()
                    await db.refresh(taller_profile)
                
                # Create technicians
                for tech_name in ws_data["techs"]:
                    res_tech = await db.execute(select(Tecnico).where(
                        Tecnico.taller_id == taller_profile.id,
                        Tecnico.nombre == tech_name
                    ))
                    if not res_tech.scalar_one_or_none():
                        db.add(Tecnico(
                            taller_id=taller_profile.id,
                            nombre=tech_name,
                            telefono="+59170000000",
                            disponible=True,
                            latitud=ws_data["latitud"],
                            longitud=ws_data["longitud"],
                            tenant_id=tenant_id
                        ))
            
            await db.commit()
            
    print("✅ Base de datos sembrada con la configuración ALTERNATIVA exitosamente.")
    print("   -> Creados 4 Tenants (patrulla-vial, clinica-del-auto, vip-road-assist, scz-asistencia)")
    print("   -> Creados Clientes, Vehículos, Talleres y Técnicos en Santa Cruz de la Sierra.")
    print("   -> CERO Incidentes, Emergencias, Pagos, Cotizaciones o Reseñas.")

if __name__ == "__main__":
    asyncio.run(seed_alternative_data())
