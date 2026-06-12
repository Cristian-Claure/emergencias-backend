from typing import Any
from sqladmin import ModelView
from wtforms import PasswordField

from sqladmin.filters import (
    BooleanFilter,
    AllUniqueStringValuesFilter,
    StaticValuesFilter,
    ForeignKeyFilter,
    OperationColumnFilter,
)

from app.models.usuario import Usuario
from app.models.vehiculo import Vehiculo
from app.models.taller import Taller
from app.models.tecnico import Tecnico
from app.models.incidente import Incidente
from app.models.evidencia import Evidencia
from app.models.estado_log import EstadoLog
from app.models.pago import Pago
from app.models.cotizacion import Cotizacion
from app.models.review import Review
from app.models.sync_log import SyncLog
from app.models.tenant import Tenant

class UsuarioAdmin(ModelView, model=Usuario):
    column_list = ["id", "tenant_id", "nombre", "email", "telefono", "tipo", "created_at"]
    column_searchable_list = ["nombre", "email", "telefono"]
    
    column_filters = [
        StaticValuesFilter(Usuario.tipo, [("cliente", "Cliente"), ("taller", "Taller"), ("admin", "Administrador")], title="Rol / Tipo"),
        OperationColumnFilter(Usuario.tenant_id, title="Inquilino"),
        OperationColumnFilter(Usuario.created_at, title="Fecha Registro"),
    ]
    
    column_sortable_list = ["nombre", "email", "tipo", "created_at"]
    column_details_exclude_list = ["password_hash"]
    
    form_excluded_columns = ["vehiculos", "incidentes", "created_at", "push_subscription"]
    form_overrides = {
        "password_hash": PasswordField,
    }
    form_args = {
        "password_hash": {
            "label": "Contraseña (dejar en blanco para no modificar)",
        }
    }
    
    column_labels = {
        "id": "ID Usuario",
        "tenant_id": "Inquilino (Tenant)",
        "nombre": "Nombre Completo",
        "email": "Correo Electrónico",
        "telefono": "Teléfono / Celular",
        "tipo": "Rol / Tipo",
        "password_hash": "Contraseña",
        "created_at": "Fecha Registro",
    }
    
    can_export = True
    name = "Usuario"
    name_plural = "Usuarios"
    icon = "fa-solid fa-users"

    async def on_model_change(self, data: dict, model: Any, is_created: bool) -> None:
        if "password_hash" in data:
            passwd = data["password_hash"]
            if not passwd and not is_created:
                # If editing and password is blank, do not change the password
                del data["password_hash"]
            elif passwd:
                # Hash the password if it's not already a bcrypt hash
                if not (passwd.startswith("$2b$") or passwd.startswith("$2a$")):
                    from app.core.security import get_password_hash
                    data["password_hash"] = get_password_hash(passwd)


class VehiculoAdmin(ModelView, model=Vehiculo):
    column_list = ["id", "tenant_id", "usuario", "marca", "modelo", "año", "placa", "color"]
    column_searchable_list = ["placa", "marca", "modelo"]
    
    column_filters = [
        OperationColumnFilter(Vehiculo.tenant_id, title="Inquilino"),
        OperationColumnFilter(Vehiculo.marca, title="Marca"),
        OperationColumnFilter(Vehiculo.año, title="Año"),
    ]
    
    column_sortable_list = ["marca", "modelo", "año", "placa"]
    
    form_excluded_columns = ["incidentes"]
    column_labels = {
        "id": "ID Vehículo",
        "tenant_id": "Inquilino (Tenant)",
        "usuario": "Propietario / Cliente",
        "usuario_id": "ID de Propietario",
        "marca": "Marca",
        "modelo": "Modelo",
        "año": "Año",
        "placa": "Placa patente",
        "color": "Color",
    }
    
    can_export = True
    name = "Vehículo"
    name_plural = "Vehículos"
    icon = "fa-solid fa-car"


class TallerAdmin(ModelView, model=Taller):
    column_list = ["id", "tenant_id", "nombre", "email", "telefono", "activo", "rating", "comision_porcentaje"]
    column_searchable_list = ["nombre", "email", "telefono"]
    
    column_filters = [
        BooleanFilter(Taller.activo, title="Activo"),
        OperationColumnFilter(Taller.tenant_id, title="Inquilino"),
        OperationColumnFilter(Taller.rating, title="Calificación"),
    ]
    
    column_sortable_list = ["nombre", "rating", "comision_porcentaje"]
    
    form_excluded_columns = ["tecnicos", "incidentes", "ubicacion"]
    column_labels = {
        "id": "ID Taller",
        "tenant_id": "Inquilino (Tenant)",
        "nombre": "Nombre Taller",
        "email": "Correo Electrónico",
        "telefono": "Teléfono / Celular",
        "direccion": "Dirección Física",
        "latitud": "Latitud GPS",
        "longitud": "Longitud GPS",
        "especialidades": "Especialidades (JSON)",
        "comision_porcentaje": "Porcentaje de Comisión (%)",
        "activo": "Estado Activo",
        "rating": "Calificación Promedio",
    }
    
    can_export = True
    name = "Taller"
    name_plural = "Talleres"
    icon = "fa-solid fa-screwdriver-wrench"


class TecnicoAdmin(ModelView, model=Tecnico):
    column_list = ["id", "tenant_id", "taller", "nombre", "telefono", "disponible"]
    column_searchable_list = ["nombre", "telefono"]
    
    column_filters = [
        BooleanFilter(Tecnico.disponible, title="Disponible"),
        OperationColumnFilter(Tecnico.tenant_id, title="Inquilino"),
        ForeignKeyFilter(Tecnico.taller_id, Taller.nombre, Taller, title="Taller"),
    ]
    
    column_sortable_list = ["nombre", "disponible"]
    
    form_excluded_columns = ["incidentes", "ubicacion_actual"]
    column_labels = {
        "id": "ID Técnico",
        "tenant_id": "Inquilino (Tenant)",
        "taller": "Taller Perteneciente",
        "taller_id": "ID Taller",
        "nombre": "Nombre Técnico",
        "telefono": "Teléfono / Celular",
        "disponible": "Está Disponible",
        "latitud": "Latitud Actual GPS",
        "longitud": "Longitud Actual GPS",
    }
    
    can_export = True
    name = "Técnico"
    name_plural = "Técnicos"
    icon = "fa-solid fa-user-gear"


class IncidenteAdmin(ModelView, model=Incidente):
    column_list = [
        "id", 
        "tenant_id",
        "cliente", 
        "vehiculo", 
        "estado", 
        "tipo_problema", 
        "prioridad", 
        "confianza_ia",
        "monto_acordado",
        "created_at"
    ]
    column_searchable_list = ["id", "descripcion_texto", "local_id"]
    
    column_filters = [
        StaticValuesFilter(Incidente.estado, [("pendiente", "Pendiente"), ("en_proceso", "En Proceso"), ("atendido", "Atendido"), ("cancelado", "Cancelado")], title="Estado"),
        StaticValuesFilter(Incidente.tipo_problema, [("batería", "Batería"), ("llanta", "Llanta"), ("choque", "Choque"), ("motor", "Motor"), ("incierto", "Incierto"), ("otro", "Otro")], title="Tipo Problema"),
        StaticValuesFilter(Incidente.prioridad, [("alta", "Alta"), ("media", "Media"), ("baja", "Baja")], title="Prioridad"),
        OperationColumnFilter(Incidente.tenant_id, title="Inquilino"),
        OperationColumnFilter(Incidente.created_at, title="Creado el"),
    ]
    
    column_sortable_list = ["estado", "prioridad", "confianza_ia", "created_at"]
    
    form_excluded_columns = ["evidencias", "estado_logs", "pagos", "reviews", "created_at", "updated_at", "ubicacion"]
    column_labels = {
        "id": "ID Incidente",
        "tenant_id": "Inquilino (Tenant)",
        "local_id": "ID Local (App)",
        "cliente": "Cliente / Afectado",
        "cliente_id": "ID Cliente",
        "vehiculo": "Vehículo Asociado",
        "vehiculo_id": "ID Vehículo",
        "latitud": "Latitud Emergencia",
        "longitud": "Longitud Emergencia",
        "descripcion_texto": "Descripción del Problema",
        "estado": "Estado de Atención",
        "tipo_problema": "Clasificación de Incidente",
        "prioridad": "Prioridad Emergencia",
        "confianza_ia": "Confianza Clasificación IA",
        "monto_acordado": "Monto Acordado (Bs.)",
        "taller": "Taller Asignado",
        "taller_id": "ID Taller",
        "tecnico": "Técnico Despachado",
        "tecnico_id": "ID Técnico",
        "resumen_ia": "Resumen IA (JSON)",
        "created_at": "Creado el",
        "updated_at": "Última Actualización",
    }
    
    can_export = True
    name = "Incidente"
    name_plural = "Incidentes"
    icon = "fa-solid fa-triangle-exclamation"


class EvidenciaAdmin(ModelView, model=Evidencia):
    column_list = ["id", "tenant_id", "incidente_id", "tipo", "url_gcs"]
    column_searchable_list = ["incidente_id"]
    
    column_filters = [
        StaticValuesFilter(Evidencia.tipo, [("imagen", "Imagen"), ("video", "Video"), ("audio", "Audio"), ("documento", "Documento")], title="Tipo Evidencia"),
        OperationColumnFilter(Evidencia.tenant_id, title="Inquilino"),
    ]
    
    column_labels = {
        "id": "ID Evidencia",
        "tenant_id": "Inquilino (Tenant)",
        "incidente_id": "ID de Incidente",
        "tipo": "Tipo de Archivo",
        "url_gcs": "Enlace Google Cloud Storage",
    }
    
    can_export = True
    name = "Evidencia"
    name_plural = "Evidencias"
    icon = "fa-solid fa-file-invoice"


class EstadoLogAdmin(ModelView, model=EstadoLog):
    column_list = ["id", "tenant_id", "incidente_id", "estado_anterior", "estado_nuevo", "timestamp"]
    column_searchable_list = ["incidente_id"]
    
    column_filters = [
        OperationColumnFilter(EstadoLog.estado_anterior, title="Estado Previo"),
        OperationColumnFilter(EstadoLog.estado_nuevo, title="Nuevo Estado"),
        OperationColumnFilter(EstadoLog.tenant_id, title="Inquilino"),
        OperationColumnFilter(EstadoLog.timestamp, title="Fecha y Hora"),
    ]
    
    column_sortable_list = ["timestamp"]
    
    column_labels = {
        "id": "ID Historial",
        "tenant_id": "Inquilino (Tenant)",
        "incidente_id": "ID de Incidente",
        "estado_anterior": "Estado Previo",
        "estado_nuevo": "Nuevo Estado",
        "timestamp": "Fecha y Hora Evento",
    }
    
    can_export = True
    name = "Historial de Estado"
    name_plural = "Historiales de Estado"
    icon = "fa-solid fa-clock-rotate-left"


class PagoAdmin(ModelView, model=Pago):
    column_list = ["id", "tenant_id", "incidente_id", "monto_total", "comision_plataforma", "estado", "created_at"]
    column_searchable_list = ["incidente_id"]
    
    column_filters = [
        StaticValuesFilter(Pago.estado, [("pendiente", "Pendiente"), ("completado", "Completado"), ("fallido", "Fallido")], title="Estado Pago"),
        OperationColumnFilter(Pago.tenant_id, title="Inquilino"),
        OperationColumnFilter(Pago.created_at, title="Fecha Transacción"),
    ]
    
    column_sortable_list = ["monto_total", "created_at"]
    
    column_labels = {
        "id": "ID Transacción Pago",
        "tenant_id": "Inquilino (Tenant)",
        "incidente_id": "ID de Incidente",
        "monto_total": "Monto Total Cobrado",
        "comision_plataforma": "Comisión Plataforma",
        "estado": "Estado de Transacción",
        "created_at": "Fecha de Transacción",
    }
    
    can_export = True
    name = "Pago"
    name_plural = "Pagos"
    icon = "fa-solid fa-credit-card"


class CotizacionAdmin(ModelView, model=Cotizacion):
    column_list = ["id", "tenant_id", "incidente_id", "taller", "monto", "estado", "created_at"]
    column_searchable_list = ["incidente_id"]
    
    column_filters = [
        StaticValuesFilter(Cotizacion.estado, [("pendiente", "Pendiente"), ("enviado", "Enviado"), ("aceptado", "Aceptado"), ("rechazado", "Rechazado")], title="Estado Cotización"),
        OperationColumnFilter(Cotizacion.tenant_id, title="Inquilino"),
        OperationColumnFilter(Cotizacion.created_at, title="Fecha Cotización"),
    ]
    
    column_sortable_list = ["monto", "created_at"]
    
    column_labels = {
        "id": "ID Cotización",
        "tenant_id": "Inquilino (Tenant)",
        "incidente_id": "ID de Incidente",
        "taller": "Taller Postulante",
        "taller_id": "ID Taller",
        "monto": "Costo Estimado",
        "estado": "Estado de Aceptación",
        "created_at": "Fecha de Cotización",
    }
    
    can_export = True
    name = "Cotización"
    name_plural = "Cotizaciones"
    icon = "fa-solid fa-file-invoice-dollar"


class ReviewAdmin(ModelView, model=Review):
    column_list = ["id", "tenant_id", "incidente_id", "taller", "cliente", "calificacion", "created_at"]
    column_searchable_list = ["incidente_id"]
    
    column_filters = [
        OperationColumnFilter(Review.calificacion, title="Calificación (Estrellas)"),
        OperationColumnFilter(Review.tenant_id, title="Inquilino"),
        OperationColumnFilter(Review.created_at, title="Fecha Publicación"),
    ]
    
    column_sortable_list = ["calificacion", "created_at"]
    
    column_labels = {
        "id": "ID Reseña",
        "tenant_id": "Inquilino (Tenant)",
        "incidente_id": "ID de Incidente",
        "taller": "Taller Reseñado",
        "taller_id": "ID Taller",
        "cliente": "Cliente Evaluador",
        "cliente_id": "ID Cliente",
        "calificacion": "Calificación (Estrellas)",
        "comentario": "Comentario / Reseña",
        "created_at": "Fecha Publicación",
    }
    
    can_export = True
    name = "Reseña"
    name_plural = "Reseñas"
    icon = "fa-solid fa-star"


class SyncLogAdmin(ModelView, model=SyncLog):
    column_list = ["id", "tenant_id", "device_id", "incidente_id", "local_id", "status", "timestamp"]
    column_searchable_list = ["device_id", "incidente_id", "local_id"]
    
    column_filters = [
        OperationColumnFilter(SyncLog.status, title="Estado Sync"),
        OperationColumnFilter(SyncLog.tenant_id, title="Inquilino"),
        OperationColumnFilter(SyncLog.timestamp, title="Fecha Registro"),
    ]
    
    column_sortable_list = ["timestamp"]
    
    column_labels = {
        "id": "ID Sync Log",
        "tenant_id": "Inquilino (Tenant)",
        "device_id": "ID de Dispositivo",
        "incidente_id": "ID de Incidente",
        "local_id": "ID Local (App)",
        "status": "Estado Sincronización",
        "timestamp": "Fecha de Registro",
    }
    
    can_export = True
    name = "Log de Sincronización"
    name_plural = "Logs de Sincronización"
    icon = "fa-solid fa-rotate"


class TenantAdmin(ModelView, model=Tenant):
    column_list = ["id", "nombre"]
    column_searchable_list = ["id", "nombre"]
    column_sortable_list = ["id", "nombre"]
    
    column_labels = {
        "id": "ID del Inquilino (Tenant ID)",
        "nombre": "Nombre de la Empresa / Tenant",
    }
    
    form_include_pk = True
    can_export = True
    name = "Inquilino (Tenant)"
    name_plural = "Inquilinos (Tenants)"
    icon = "fa-solid fa-building"


