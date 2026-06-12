# 🚗 Backend - Plataforma Inteligente de Emergencias Vehicular Multi-Tenant PWA

Bienvenido al backend de la plataforma de auxilio mecánico inmediato. Este backend está desarrollado en **FastAPI** con **SQLAlchemy 2.0 (Async)**, **Celery** (procesamiento asíncrono con IA via Gemini), **WebSockets** y **SQLite** (entorno de pruebas local).

---

## 🌟 Arquitectura Multi-Tenant

La plataforma soporta aislamiento multi-inquilino rígido utilizando una estrategia de **identificador de inquilino compartido (tenant_id) en el nivel de fila**. 

### 1. Extracción del Tenant Context
* Cada petición HTTP debe incluir la cabecera `X-Tenant-ID` (ej. `auxilio-norte` o `mecanicos-express`).
* En su defecto, se puede pasar el parámetro de consulta `?tenant_id=...`.
* La base de datos y la sesión extraen este valor dinámicamente y lo guardan de forma segura en un hilo/corutina-safe `contextvars.ContextVar` en `app/core/tenant.py`.
* Cualquier consulta SQLAlchemy filtra automáticamente los resultados utilizando `Model.tenant_id == get_current_tenant()`.

### 2. Aislamiento de Autenticación y Datos
* **Seguridad de Tokens**: Si un usuario tiene un token emitido para el Tenant A, pero intenta hacer peticiones con la cabecera `X-Tenant-ID` del Tenant B, el sistema lo rechazará con `401 Unauthorized` ya que las búsquedas de credenciales no cruzan las fronteras de los tenants.
* **Aislamiento en Cascada**: Los registros hijos (Vehículos, Incidentes, Cotizaciones, Reviews, Logs de Estado) guardan y validan estrictamente el `tenant_id` correspondiente a su contexto activo.

---

## 🛠️ Nuevos Endpoints y Flujos de Trabajo

### 1. Sincronización Offline (`POST /api/v1/incidentes/sync`)
Permite a la PWA sincronizar incidentes reportados localmente cuando el dispositivo del cliente recupera la conexión a internet.
* **Anti-Duplicado**: Compara de forma atómica la tupla `(local_id, tenant_id)`. Si ya existe en la base de datos, omite la creación, registra el evento en `SyncLog` como exitoso y devuelve la información existente para evitar registros duplicados.
* **Encolado IA**: Los incidentes nuevos son automáticamente encolados en el Pipeline Celery para su análisis y procesamiento de IA asíncrono.

### 2. Licitación Mecánica y Cotizaciones (`/api/v1/cotizaciones/`)
Permite flujos competitivos entre talleres para incidentes clasificados.
* `POST /cotizaciones/`: Un taller registrado en el tenant puede enviar una oferta estimando costo, tiempo y descripción del auxilio. El estado del incidente pasa a `"cotizado"`.
* `GET /cotizaciones/incidente/{incidente_id}`: El cliente ve todas las ofertas ordenadas por menor precio.
* `POST /cotizaciones/{id}/aceptar`: El cliente acepta una oferta. Automáticamente:
  - Marca la cotización ganadora como `"aceptado"` y las competidoras como `"rechazado"`.
  - Asigna de manera oficial el taller e inmoviliza a un técnico disponible.
  - Actualiza el incidente al estado `"en_camino"` (el técnico está viajando).
  - Emite logs históricos de estado y notifica en tiempo real por WebSockets.
* `POST /cotizaciones/{id}/rechazar`: Descarta ofertas individuales.

### 3. Calificaciones y Reviews (`POST /api/v1/reviews/`)
* Cuando se completa el servicio (`"atendido"` o `"pagado"`), el cliente puede calificar al taller con 1.0 a 5.0 estrellas.
* **Recálculo Dinámico**: Al recibir una calificación, el backend recalcula inmediatamente el promedio matemático de todas las reviews correspondientes a ese taller *dentro del mismo tenant* y actualiza el campo `rating` en el perfil del `Taller`.

### 4. Telemetría y Mapa de Calor (`GET /api/v1/kpis/`)
Devuelve un panel analítico completo para administradores y talleres:
* **Métricas Básicas**: Total de incidentes, tasa de cancelaciones, promedio de tiempos de resolución dinámicos y rating general de talleres.
* **Financiero**: Total facturado y comisiones retenidas por la plataforma (10%).
* **Distribución de Estado e IA**: Desglose por tipos de problemas y prioridades.
* **Mapa de Calor**: Coordenadas geográficas de todos los incidentes para renderizar mapas de calor interactivos en el frontend.

### 5. Selección Manual de Taller (`POST /api/v1/incidentes/{id}/seleccionar-taller`)
* Si la IA no clasifica con alta confianza o el cliente prefiere no esperar la asignación automática, el cliente puede listar talleres activos de su tenant (`GET /api/v1/clientes/talleres`) y elegir uno manualmente. Esto asigna al taller y técnico inmediatamente, pasando a `"en_camino"`.

---

## 🛰️ WebSockets Multi-Tenant

* Los endpoints de comunicación en tiempo real `/ws/incidente/{incidente_id}` y `/ws/taller/{taller_id}` leen la cabecera/parámetro `tenant_id` en la conexión.
* El WebSocket Manager (`ConnectionManager`) aísla la suscripción de canales bajo el namespace `"tenant_id:group"`. Un broadcast del incidente en el Tenant A jamás podrá filtrarse al Tenant B.

---

## 🧪 Pruebas e Inicialización

### Inicializar Base de Datos y Datos Semilla
Para limpiar la base de datos local y poblarla con 2 tenants aislados (`"Auxilio Norte"` y `"Mecánicos Express"`), incidentes de prueba, cotizaciones activas, reviews y datos históricos de KPIs, ejecuta:
```bash
.venv/bin/python seed.py
```

### Ejecutar Pruebas de Aislamiento
Para verificar programáticamente el correcto comportamiento y aislamiento estricto de accesos cruzados, ejecuta:
```bash
.venv/bin/python test_isolation.py
```
*Si todo funciona correctamente, verás el reporte `ALL ISOLATION TESTS COMPLETED SUCCESSFULLY!` confirmando 100% de protección de datos.*

---

## 💾 Gestión de Migraciones con Alembic

El proyecto utiliza **Alembic** para el control de versiones y migraciones de la base de datos, garantizando una evolución segura del esquema en producción.

### 1. Inicializar/Aplicar Migraciones al Arrancar
Para aplicar todas las migraciones existentes a la base de datos local o de producción, ejecuta:
```bash
.venv/bin/alembic upgrade head
```

### 2. Crear una nueva Migración tras modificar Modelos
Si modificas algún modelo de datos en `app/models/`, genera automáticamente una nueva migración con:
```bash
.venv/bin/alembic revision --autogenerate -m "nombre_de_la_migracion"
```

### 3. Revertir la última migración
Si necesitas volver atrás una migración, puedes ejecutar:
```bash
.venv/bin/alembic downgrade -1
```
