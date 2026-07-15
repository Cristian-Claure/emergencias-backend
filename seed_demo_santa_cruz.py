"""
Población demo local para Auxilio.AI / Emergencias Vehiculares.

Uso:
    python seed_demo_santa_cruz.py --reset

IMPORTANTE:
- Detener el backend antes de ejecutar este script.
- El script elimina y recrea todas las tablas de la base configurada.
- Para la presentación se espera SQLite local:
  DATABASE_URL=sqlite+aiosqlite:///./emergencias.db
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from app.core.database import Base, async_session_maker, engine
from app.core.security import get_password_hash
from app.models.base import get_uuid
from app.models.cotizacion import Cotizacion
from app.models.estado_log import EstadoLog
from app.models.evidencia import Evidencia
from app.models.incidente import Incidente
from app.models.pago import Pago
from app.models.review import Review
from app.models.sync_log import SyncLog
from app.models.taller import Taller
from app.models.tecnico import Tecnico
from app.models.tenant import Tenant
from app.models.usuario import Usuario
from app.models.vehiculo import Vehiculo


PRIMARY_TENANT = "auxilio-norte"
SECONDARY_TENANT = "mecanicos-express"

PROBLEM_DETAILS: dict[str, dict[str, Any]] = {
    "batería": {
        "priority": "media",
        "confidence": 0.94,
        "summary": "Posible batería descargada o terminales con falso contacto.",
        "recommendation": "Verificar voltaje, terminales y sistema de carga antes del cambio.",
        "svg": "bateria.svg",
    },
    "llanta": {
        "priority": "media",
        "confidence": 0.97,
        "summary": "Neumático sin presión o con daño visible en la banda lateral.",
        "recommendation": "Asegurar el vehículo y realizar cambio o reparación temporal.",
        "svg": "llanta.svg",
    },
    "motor": {
        "priority": "alta",
        "confidence": 0.89,
        "summary": "Falla mecánica que impide continuar la marcha con seguridad.",
        "recommendation": "Realizar diagnóstico inicial y remolcar si existe riesgo de daño mayor.",
        "svg": "motor.svg",
    },
    "choque": {
        "priority": "alta",
        "confidence": 0.96,
        "summary": "Incidente con daño de carrocería y posible inmovilización.",
        "recommendation": "Señalizar la zona, verificar ocupantes y coordinar grúa.",
        "svg": "choque.svg",
    },
    "otro": {
        "priority": "baja",
        "confidence": 0.76,
        "summary": "Solicitud de asistencia general pendiente de verificación técnica.",
        "recommendation": "Contactar al conductor y realizar inspección en el lugar.",
        "svg": "asistencia.svg",
    },
}

LOCATIONS = [
    ("Equipetrol Norte", -17.7588, -63.1965),
    ("Av. San Martín, Equipetrol", -17.7634, -63.1942),
    ("Av. Banzer, 5.º anillo", -17.7438, -63.1840),
    ("Av. Cristo Redentor, 4.º anillo", -17.7624, -63.1776),
    ("Av. Beni, 4.º anillo", -17.7561, -63.1718),
    ("Puente Mario Foianini, ingreso al Urubó", -17.7662, -63.2157),
    ("Av. Roca y Coronado, 4.º anillo", -17.7965, -63.2108),
    ("Radial 17½, 5.º anillo", -17.8171, -63.2228),
    ("Doble Vía La Guardia, km 9", -17.8452, -63.2275),
    ("Av. Santos Dumont, 4.º anillo", -17.8184, -63.1860),
    ("Plan 3000, avenida principal", -17.8327, -63.1419),
    ("Av. Virgen de Cotoca, 4.º anillo", -17.7908, -63.1467),
    ("Pampa de la Isla", -17.7738, -63.1237),
    ("Carretera a Cotoca", -17.7995, -63.0995),
    ("Zona Mutualista", -17.7704, -63.1589),
    ("Centro, 1.er anillo", -17.7842, -63.1814),
]

INCIDENT_TEMPLATES = [
    ("batería", "El vehículo no enciende después de permanecer estacionado; las luces del tablero se ven débiles."),
    ("llanta", "La llanta delantera derecha perdió presión y el conductor no cuenta con herramientas."),
    ("motor", "El motor perdió fuerza y se encendió la luz de temperatura; el vehículo quedó detenido."),
    ("otro", "El vehículo quedó sin combustible cerca de una estación de servicio."),
    ("choque", "Colisión leve sin heridos; el vehículo requiere inspección y posible remolque."),
    ("batería", "Se escucha un clic al girar la llave, pero el motor de arranque no responde."),
    ("llanta", "Neumático posterior con corte lateral; no es seguro continuar la marcha."),
    ("motor", "Se detectó humo y olor a refrigerante; el conductor apagó el motor preventivamente."),
    ("otro", "Las llaves quedaron dentro del vehículo y se solicita apertura segura."),
    ("choque", "El vehículo impactó contra el cordón y presenta daño en la suspensión delantera."),
    ("batería", "Batería descargada luego de dejar las luces encendidas durante varias horas."),
    ("llanta", "Pinchadura en ruta; se requiere cambio por la llanta de auxilio."),
    ("motor", "El motor gira, pero no enciende; posible falla de combustible o encendido."),
    ("otro", "Solicitud de remolque preventivo por falla eléctrica intermitente."),
    ("choque", "Accidente menor con daños en el parachoques; se requiere grúa para traslado."),
    ("motor", "Ruido metálico fuerte y pérdida de aceite debajo del vehículo."),
]

STATUS_SEQUENCE = [
    "pendiente",
    "clasificado",
    "cotizado",
    "en_camino",
    "en_proceso",
    "atendido",
    "pagado",
    "cancelado",
]

TENANT_DATA = {
    PRIMARY_TENANT: {
        "name": "Auxilio Oriente 24/7",
        "admin": ("Administrador Auxilio Oriente", "admin@admin.com", "+591 700-10001"),
        "clients": [
            ("Juan Carlos Rojas", "cliente@cliente.com", "+591 770-21001", "Toyota", "Hilux", "2022", "4567-XAB", "Blanco"),
            ("María Fernanda Suárez", "cliente2@cliente.com", "+591 770-21002", "Suzuki", "Swift", "2021", "3241-KRT", "Rojo"),
            ("Diego Andrés Vaca", "cliente3@cliente.com", "+591 770-21003", "Nissan", "Frontier", "2020", "5872-PDS", "Gris"),
            ("Carla Andrea Méndez", "cliente4@cliente.com", "+591 770-21004", "Chevrolet", "Tracker", "2023", "7410-LBA", "Azul"),
            ("Luis Fernando Salvatierra", "cliente5@cliente.com", "+591 770-21005", "Kia", "Sportage", "2022", "6325-RCN", "Plateado"),
            ("Paola Justiniano", "cliente6@cliente.com", "+591 770-21006", "Hyundai", "Tucson", "2021", "2984-FGX", "Negro"),
            ("Jorge Ortiz Ribera", "cliente7@cliente.com", "+591 770-21007", "Toyota", "Corolla", "2019", "4117-AVS", "Blanco"),
            ("Valeria Roca Antelo", "cliente8@cliente.com", "+591 770-21008", "Suzuki", "Vitara", "2020", "8653-NEM", "Verde"),
        ],
        "workshops": [
            {
                "name": "Taller Central SCZ",
                "email": "taller@taller.com",
                "phone": "+591 3 344-5566",
                "address": "Av. Cristo Redentor, entre 3.er y 4.º anillo",
                "lat": -17.7738,
                "lng": -63.1785,
                "specialties": ["motor", "frenos", "batería", "llanta"],
                "rating": 4.7,
                "techs": [
                    ("Carlos Andrés Mamani", "+591 750-31001"),
                    ("Pedro Luis López", "+591 750-31002"),
                    ("Andrea Chávez Méndez", "+591 750-31003"),
                ],
            },
            {
                "name": "Mecánica Rápida Equipetrol",
                "email": "taller2@taller.com",
                "phone": "+591 3 341-2288",
                "address": "Av. San Martín, zona Equipetrol",
                "lat": -17.7628,
                "lng": -63.1944,
                "specialties": ["batería", "llanta", "motor", "eléctrico"],
                "rating": 4.8,
                "techs": [
                    ("Miguel Ángel Rojas", "+591 750-32001"),
                    ("José Manuel Flores", "+591 750-32002"),
                    ("Rocío Fernanda Vaca", "+591 750-32003"),
                ],
            },
            {
                "name": "Grúas y Auxilio La Guardia",
                "email": "taller3@taller.com",
                "phone": "+591 3 356-7788",
                "address": "Doble Vía La Guardia, km 8½",
                "lat": -17.8425,
                "lng": -63.2242,
                "specialties": ["remolque", "choque", "motor", "llanta"],
                "rating": 4.6,
                "techs": [
                    ("Luis Fernando Salvatierra", "+591 750-33001"),
                    ("Óscar Pinto Suárez", "+591 750-33002"),
                    ("Daniel Ribera Castro", "+591 750-33003"),
                ],
            },
        ],
        "incidents": 20,
    },
    SECONDARY_TENANT: {
        "name": "Mecánicos Express Santa Cruz",
        "admin": ("Administrador Mecánicos Express", "admin_me@admin.com", "+591 700-20001"),
        "clients": [
            ("René Velásquez", "cliente_me@cliente.com", "+591 760-41001", "Toyota", "Corolla Cross", "2023", "9164-TCR", "Plateado"),
            ("Gabriela Justiniano", "cliente2_me@cliente.com", "+591 760-41002", "Nissan", "Sentra", "2020", "2408-SNT", "Blanco"),
            ("Marco Antonio Rivero", "cliente3_me@cliente.com", "+591 760-41003", "Ford", "Ranger", "2022", "5731-FRD", "Rojo"),
            ("Daniela Soria", "cliente4_me@cliente.com", "+591 760-41004", "Mazda", "CX-5", "2021", "6820-MZD", "Azul"),
            ("Sergio Añez", "cliente5_me@cliente.com", "+591 760-41005", "Mitsubishi", "L200", "2019", "3597-LDO", "Gris"),
            ("Natalia Chávez", "cliente6_me@cliente.com", "+591 760-41006", "Honda", "CR-V", "2022", "7482-HCV", "Negro"),
        ],
        "workshops": [
            {
                "name": "Mecánicos Express Norte",
                "email": "taller_me@taller.com",
                "phone": "+591 3 342-7010",
                "address": "Av. Banzer, 6.º anillo",
                "lat": -17.7338,
                "lng": -63.1829,
                "specialties": ["motor", "batería", "llanta", "remolque"],
                "rating": 4.7,
                "techs": [
                    ("Roberto Vaca Durán", "+591 751-51001"),
                    ("Samuel Rojas Méndez", "+591 751-51002"),
                    ("Eliana Hurtado Paz", "+591 751-51003"),
                ],
            },
            {
                "name": "Auto Servicio Virgen de Cotoca",
                "email": "taller2_me@taller.com",
                "phone": "+591 3 348-2190",
                "address": "Av. Virgen de Cotoca, 4.º anillo",
                "lat": -17.7904,
                "lng": -63.1475,
                "specialties": ["frenos", "batería", "llanta", "eléctrico"],
                "rating": 4.5,
                "techs": [
                    ("Hugo Banzer Molina", "+591 751-52001"),
                    ("Alejandro Torrico", "+591 751-52002"),
                    ("Mariela Céspedes", "+591 751-52003"),
                ],
            },
            {
                "name": "Remolques del Oriente",
                "email": "taller3_me@taller.com",
                "phone": "+591 3 339-9011",
                "address": "Av. Roca y Coronado, 5.º anillo",
                "lat": -17.8032,
                "lng": -63.2148,
                "specialties": ["remolque", "choque", "motor"],
                "rating": 4.6,
                "techs": [
                    ("Marcos Suárez Pinto", "+591 751-53001"),
                    ("David Ortiz Vaca", "+591 751-53002"),
                    ("Patricia Melgar", "+591 751-53003"),
                ],
            },
        ],
        "incidents": 12,
    },
}


def create_demo_svgs() -> None:
    output_dir = Path(__file__).resolve().parent / "static" / "uploads" / "demo"
    output_dir.mkdir(parents=True, exist_ok=True)

    labels = {
        "bateria.svg": "Batería descargada",
        "llanta.svg": "Neumático averiado",
        "motor.svg": "Falla de motor",
        "choque.svg": "Daño por colisión",
        "asistencia.svg": "Asistencia general",
    }

    for filename, label in labels.items():
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="540" viewBox="0 0 960 540">
  <rect width="960" height="540" fill="#eef6f2"/>
  <rect x="60" y="60" width="840" height="420" rx="32" fill="#ffffff" stroke="#0f9f6e" stroke-width="5"/>
  <circle cx="480" cy="215" r="72" fill="#0f9f6e" opacity="0.16"/>
  <path d="M405 285h150l35 52H370l35-52Zm24-70h102l24 70H405l24-70Z" fill="#0f9f6e"/>
  <text x="480" y="395" text-anchor="middle" font-family="Arial, sans-serif" font-size="34" font-weight="700" fill="#15352b">{label}</text>
  <text x="480" y="435" text-anchor="middle" font-family="Arial, sans-serif" font-size="20" fill="#60756d">Evidencia demostrativa · Auxilio.AI Santa Cruz</text>
</svg>"""
        (output_dir / filename).write_text(svg, encoding="utf-8")


def status_path(final_status: str) -> list[str]:
    if final_status == "cancelado":
        return ["pendiente", "cancelado"]

    ordered = [
        "pendiente",
        "clasificado",
        "cotizado",
        "en_camino",
        "en_proceso",
        "atendido",
        "pagado",
    ]
    return ordered[: ordered.index(final_status) + 1]


def note_for_status(status: str, location_name: str) -> str:
    notes = {
        "pendiente": f"Emergencia registrada desde {location_name}.",
        "clasificado": "Clasificación automática revisada y confirmada.",
        "cotizado": "Solicitud enviada a talleres cercanos para cotización.",
        "en_camino": "Cotización aceptada y técnico asignado en ruta.",
        "en_proceso": "Técnico presente en el lugar y servicio iniciado.",
        "atendido": "Asistencia finalizada satisfactoriamente.",
        "pagado": "Pago confirmado y caso cerrado.",
        "cancelado": "Solicitud cancelada por el cliente antes de concluir el servicio.",
    }
    return notes[status]


async def seed_demo(reset: bool) -> None:
    if not reset:
        raise RuntimeError("Debes ejecutar el script con --reset para confirmar la recreación de la base.")

    db_url = str(engine.url)
    if "sqlite" not in db_url:
        print(f"ADVERTENCIA: la base configurada no es SQLite: {db_url}")

    print("Recreando la base de datos demo...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    create_demo_svgs()

    password_hashes = {
        "admin": get_password_hash("admin"),
        "taller": get_password_hash("taller"),
        "cliente": get_password_hash("cliente"),
    }

    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

    async with async_session_maker() as db:
        clients_by_tenant: dict[str, list[Usuario]] = {}
        vehicles_by_tenant: dict[str, list[Vehiculo]] = {}
        workshops_by_tenant: dict[str, list[Taller]] = {}
        techs_by_workshop: dict[str, list[Tecnico]] = {}

        # 1) Tenants, usuarios, vehículos, talleres y técnicos
        for tenant_id, data in TENANT_DATA.items():
            db.add(Tenant(id=tenant_id, nombre=data["name"]))

            admin_name, admin_email, admin_phone = data["admin"]
            db.add(
                Usuario(
                    id=get_uuid(),
                    tenant_id=tenant_id,
                    nombre=admin_name,
                    email=admin_email,
                    telefono=admin_phone,
                    password_hash=password_hashes["admin"],
                    tipo="admin",
                    created_at=now - timedelta(days=120),
                )
            )

            tenant_clients: list[Usuario] = []
            tenant_vehicles: list[Vehiculo] = []

            for index, client in enumerate(data["clients"]):
                (
                    client_name,
                    client_email,
                    client_phone,
                    brand,
                    model,
                    year,
                    plate,
                    color,
                ) = client

                user = Usuario(
                    id=get_uuid(),
                    tenant_id=tenant_id,
                    nombre=client_name,
                    email=client_email,
                    telefono=client_phone,
                    password_hash=password_hashes["cliente"],
                    tipo="cliente",
                    created_at=now - timedelta(days=100 - index * 4),
                )
                vehicle = Vehiculo(
                    id=get_uuid(),
                    tenant_id=tenant_id,
                    usuario_id=user.id,
                    marca=brand,
                    modelo=model,
                    año=year,
                    placa=plate,
                    color=color,
                )
                db.add_all([user, vehicle])
                tenant_clients.append(user)
                tenant_vehicles.append(vehicle)

            clients_by_tenant[tenant_id] = tenant_clients
            vehicles_by_tenant[tenant_id] = tenant_vehicles

            tenant_workshops: list[Taller] = []
            for workshop_index, workshop_data in enumerate(data["workshops"]):
                workshop_user_id = get_uuid()
                db.add(
                    Usuario(
                        id=workshop_user_id,
                        tenant_id=tenant_id,
                        nombre=workshop_data["name"],
                        email=workshop_data["email"],
                        telefono=workshop_data["phone"],
                        password_hash=password_hashes["taller"],
                        tipo="taller",
                        created_at=now - timedelta(days=115 - workshop_index * 3),
                    )
                )

                workshop = Taller(
                    id=workshop_user_id,
                    tenant_id=tenant_id,
                    nombre=workshop_data["name"],
                    email=workshop_data["email"],
                    telefono=workshop_data["phone"],
                    direccion=workshop_data["address"],
                    latitud=workshop_data["lat"],
                    longitud=workshop_data["lng"],
                    especialidades=workshop_data["specialties"],
                    comision_porcentaje=10.0,
                    activo=True,
                    rating=workshop_data["rating"],
                )
                db.add(workshop)
                tenant_workshops.append(workshop)

                technicians: list[Tecnico] = []
                for tech_index, (tech_name, tech_phone) in enumerate(workshop_data["techs"]):
                    technician = Tecnico(
                        id=get_uuid(),
                        tenant_id=tenant_id,
                        taller_id=workshop.id,
                        nombre=tech_name,
                        telefono=tech_phone,
                        disponible=True,
                        latitud=workshop.latitud + (tech_index + 1) * 0.0011,
                        longitud=workshop.longitud - (tech_index + 1) * 0.0010,
                    )
                    db.add(technician)
                    technicians.append(technician)

                techs_by_workshop[workshop.id] = technicians

            workshops_by_tenant[tenant_id] = tenant_workshops

        await db.commit()

        # 2) Incidentes y datos operativos relacionados
        for tenant_position, (tenant_id, data) in enumerate(TENANT_DATA.items()):
            clients = clients_by_tenant[tenant_id]
            vehicles = vehicles_by_tenant[tenant_id]
            workshops = workshops_by_tenant[tenant_id]
            incident_count = int(data["incidents"])
            workshop_by_id = {workshop.id: workshop for workshop in workshops}
            active_technicians = [
                technician
                for workshop in workshops
                for technician in techs_by_workshop[workshop.id]
            ]
            active_technician_cursor = 0

            # Se distribuyen los estados para que dashboards y filtros tengan variedad.
            if tenant_id == PRIMARY_TENANT:
                statuses = [
                    "pendiente", "clasificado", "cotizado", "en_camino",
                    "en_proceso", "atendido", "pagado", "pagado",
                    "cancelado", "en_camino", "en_proceso", "atendido",
                    "pagado", "cotizado", "pendiente", "cancelado",
                    "atendido", "pagado", "clasificado", "en_proceso",
                ]
            else:
                statuses = [
                    "pendiente", "cotizado", "en_camino", "en_proceso",
                    "atendido", "pagado", "cancelado", "pagado",
                    "clasificado", "atendido", "cotizado", "en_camino",
                ]

            for index in range(incident_count):
                location_name, latitude, longitude = LOCATIONS[
                    (index + tenant_position * 5) % len(LOCATIONS)
                ]
                problem_type, description = INCIDENT_TEMPLATES[
                    (index + tenant_position * 3) % len(INCIDENT_TEMPLATES)
                ]
                problem = PROBLEM_DETAILS[problem_type]
                status = statuses[index]
                client = clients[index % len(clients)]
                vehicle = vehicles[index % len(vehicles)]
                active_assignment = status in {"en_camino", "en_proceso", "en_sitio"}
                if active_assignment:
                    technician = active_technicians[
                        active_technician_cursor % len(active_technicians)
                    ]
                    active_technician_cursor += 1
                    accepted_workshop = workshop_by_id[technician.taller_id]
                    technician.disponible = False
                else:
                    accepted_workshop = workshops[index % len(workshops)]
                    assigned_technicians = techs_by_workshop[accepted_workshop.id]
                    technician = assigned_technicians[index % len(assigned_technicians)]

                competing_workshop = workshops[(workshops.index(accepted_workshop) + 1) % len(workshops)]

                created_at = now - timedelta(days=45 - (index * 2) % 44, hours=index % 8)
                updated_at = created_at

                local_id = f"SCZ-{tenant_id[:4].upper()}-{index + 1:04d}"
                summary = {
                    "clasificacion": problem_type,
                    "prioridad": problem["priority"],
                    "confianza": problem["confidence"],
                    "resumen": problem["summary"],
                    "recomendacion": problem["recommendation"],
                    "zona": location_name,
                }

                has_assignment = status in {
                    "en_camino", "en_proceso", "atendido", "pagado"
                }
                agreed_amount = None
                if has_assignment:
                    base_cost = {
                        "batería": 170.0,
                        "llanta": 150.0,
                        "motor": 420.0,
                        "choque": 650.0,
                        "otro": 180.0,
                    }[problem_type]
                    agreed_amount = base_cost + (index % 4) * 25.0

                incident = Incidente(
                    id=get_uuid(),
                    tenant_id=tenant_id,
                    local_id=local_id,
                    cliente_id=client.id,
                    vehiculo_id=vehicle.id,
                    latitud=latitude,
                    longitud=longitude,
                    descripcion_texto=f"{description} Ubicación referencial: {location_name}.",
                    estado=status,
                    tipo_problema=problem_type,
                    prioridad=problem["priority"],
                    confianza_ia=problem["confidence"],
                    taller_id=accepted_workshop.id if has_assignment else None,
                    tecnico_id=technician.id if has_assignment else None,
                    resumen_ia=summary,
                    monto_acordado=agreed_amount,
                    created_at=created_at,
                    updated_at=updated_at,
                )
                db.add(incident)

                # Evidencia local demostrativa
                db.add(
                    Evidencia(
                        id=get_uuid(),
                        tenant_id=tenant_id,
                        incidente_id=incident.id,
                        tipo="imagen",
                        url_gcs=f"http://localhost:8000/static/uploads/demo/{problem['svg']}",
                        transcripcion=None,
                        analisis_ia={
                            "resultado": problem["summary"],
                            "confianza": problem["confidence"],
                            "origen": "demo_local",
                        },
                    )
                )

                # Historial de estados
                previous_status = None
                for step, path_status in enumerate(status_path(status)):
                    step_time = created_at + timedelta(minutes=step * 18)
                    db.add(
                        EstadoLog(
                            id=get_uuid(),
                            tenant_id=tenant_id,
                            incidente_id=incident.id,
                            estado_anterior=previous_status,
                            estado_nuevo=path_status,
                            timestamp=step_time,
                            nota=note_for_status(path_status, location_name),
                            actor_id=(
                                "sistema-ia"
                                if path_status == "clasificado"
                                else str(client.id)
                            ),
                        )
                    )
                    previous_status = path_status
                    updated_at = step_time

                incident.updated_at = updated_at

                # Cotizaciones
                if status in {
                    "cotizado", "en_camino", "en_proceso", "atendido", "pagado"
                }:
                    quoted_amount = agreed_amount or (
                        {
                            "batería": 170.0,
                            "llanta": 150.0,
                            "motor": 420.0,
                            "choque": 650.0,
                            "otro": 180.0,
                        }[problem_type]
                        + (index % 3) * 20.0
                    )
                    accepted = status != "cotizado"
                    db.add_all(
                        [
                            Cotizacion(
                                id=get_uuid(),
                                tenant_id=tenant_id,
                                incidente_id=incident.id,
                                taller_id=accepted_workshop.id,
                                monto=quoted_amount,
                                descripcion=f"Atención de {problem_type} con movilización incluida.",
                                tiempo_estimado=f"{25 + (index % 4) * 10} min",
                                estado="aceptada" if accepted else "pendiente",
                                created_at=created_at + timedelta(minutes=26),
                            ),
                            Cotizacion(
                                id=get_uuid(),
                                tenant_id=tenant_id,
                                incidente_id=incident.id,
                                taller_id=competing_workshop.id,
                                monto=quoted_amount + 45.0,
                                descripcion=f"Diagnóstico y asistencia alternativa para {problem_type}.",
                                tiempo_estimado=f"{40 + (index % 3) * 15} min",
                                estado="rechazada" if accepted else "pendiente",
                                created_at=created_at + timedelta(minutes=31),
                            ),
                        ]
                    )

                # Pagos y reseñas
                if status in {"atendido", "pagado"} and agreed_amount is not None:
                    payment_status = "completado" if status == "pagado" else "pendiente"
                    db.add(
                        Pago(
                            id=get_uuid(),
                            tenant_id=tenant_id,
                            incidente_id=incident.id,
                            monto_total=agreed_amount,
                            comision_plataforma=round(agreed_amount * 0.10, 2),
                            stripe_payment_intent_id=(
                                f"pi_demo_{tenant_id.replace('-', '_')}_{index + 1:04d}"
                                if status == "pagado"
                                else None
                            ),
                            estado=payment_status,
                            created_at=updated_at + timedelta(minutes=10),
                        )
                    )

                    if status == "pagado":
                        rating = [4.0, 4.5, 5.0, 5.0][index % 4]
                        comments = [
                            "Atención rápida y comunicación clara durante todo el servicio.",
                            "El técnico llegó dentro del tiempo indicado y resolvió el problema.",
                            "Buen trato, precio transparente y seguimiento desde la aplicación.",
                            "Servicio eficiente; pude continuar mi viaje sin inconvenientes.",
                        ]
                        db.add(
                            Review(
                                id=get_uuid(),
                                tenant_id=tenant_id,
                                incidente_id=incident.id,
                                taller_id=accepted_workshop.id,
                                cliente_id=client.id,
                                calificacion=rating,
                                comentario=comments[index % len(comments)],
                                created_at=updated_at + timedelta(minutes=20),
                            )
                        )

                # Sincronización offline demostrativa
                if index % 5 == 0:
                    db.add(
                        SyncLog(
                            id=get_uuid(),
                            tenant_id=tenant_id,
                            device_id=f"android-demo-{tenant_position + 1}-{index % 3 + 1}",
                            incidente_id=incident.id,
                            local_id=local_id,
                            status="success",
                            timestamp=created_at + timedelta(minutes=2),
                        )
                    )

                if status in {"en_camino", "en_proceso"}:
                    technician.disponible = False
                    technician.latitud = latitude + 0.004
                    technician.longitud = longitude - 0.003

        await db.commit()

        # 3) Recalcular ratings reales a partir de reseñas
        for tenant_id, workshops in workshops_by_tenant.items():
            for workshop in workshops:
                result = await db.execute(
                    select(func.avg(Review.calificacion)).where(
                        Review.tenant_id == tenant_id,
                        Review.taller_id == workshop.id,
                    )
                )
                average = result.scalar_one_or_none()
                if average is not None:
                    workshop.rating = round(float(average), 1)

        await db.commit()

        # 4) Resumen final
        model_counts = [
            ("Tenants", Tenant),
            ("Usuarios", Usuario),
            ("Vehículos", Vehiculo),
            ("Talleres", Taller),
            ("Técnicos", Tecnico),
            ("Incidentes", Incidente),
            ("Cotizaciones", Cotizacion),
            ("Pagos", Pago),
            ("Reviews", Review),
            ("Estado logs", EstadoLog),
            ("Evidencias", Evidencia),
            ("Sync logs", SyncLog),
        ]

        print("\nPOBLACIÓN DEMO COMPLETADA")
        print("=" * 48)
        for label, model in model_counts:
            result = await db.execute(select(func.count()).select_from(model))
            print(f"{label:<16}: {result.scalar_one()}")

        print("\nCREDENCIALES PRINCIPALES")
        print("=" * 48)
        print("Tenant principal : auxilio-norte")
        print("Admin            : admin@admin.com / admin")
        print("Taller           : taller@taller.com / taller")
        print("Cliente          : cliente@cliente.com / cliente")
        print("\nTenant secundario: mecanicos-express")
        print("Admin            : admin_me@admin.com / admin")
        print("Taller           : taller_me@taller.com / taller")
        print("Cliente          : cliente_me@cliente.com / cliente")
        print("\nFrontend local   : http://127.0.0.1:3000")
        print("Backend local    : http://localhost:8000")
        print("Swagger          : http://localhost:8000/docs")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Recrea y puebla la base demo local de Auxilio.AI para Santa Cruz."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Confirma que se eliminarán y recrearán todas las tablas.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    if not arguments.reset:
        print("No se realizaron cambios.")
        print("Ejecuta: python seed_demo_santa_cruz.py --reset")
        raise SystemExit(2)

    asyncio.run(seed_demo(reset=True))
