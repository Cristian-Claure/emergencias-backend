import json
import asyncio
from app.core.config import settings

class GeminiReporteVozService:
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.project_id = settings.GCP_PROJECT_ID
        import os
        has_gcp_creds = (
            os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") is not None or
            os.environ.get("K_SERVICE") is not None
        )
        self.enabled = (bool(self.api_key) or (bool(self.project_id) and has_gcp_creds)) and not getattr(settings, "DISABLE_IA", False)
        self.use_vertex = not bool(self.api_key) and bool(self.project_id) and has_gcp_creds and not getattr(settings, "DISABLE_IA", False)
        self.model = None
        
        if self.enabled:
            if self.use_vertex:
                try:
                    import vertexai
                    from vertexai.generative_models import GenerativeModel
                    vertexai.init(project=self.project_id, location=settings.GCP_LOCATION)
                    self.model = GenerativeModel('gemini-2.5-flash')
                    print("Gemini Voice Report Service initialized via Vertex AI.")
                except Exception as e:
                    print(f"Failed to initialize Vertex AI in Voice Report Service: {e}")
                    self.enabled = False
            else:
                try:
                    import google.generativeai as genai
                    genai.configure(api_key=self.api_key)
                    self.model = genai.GenerativeModel('gemini-2.5-flash')
                    print("Gemini Voice Report Service initialized via AI Studio.")
                except Exception as e:
                    print(f"Failed to initialize google-generativeai package: {e}")
                    self.enabled = False

    async def analizar_comando_voz(self, query_voz: str, kpis: dict) -> dict:
        """
        Processes a voice query (transcribed to text) from the workshop administrator
        and generates a smart dynamic report using the tenant's current KPIs.
        """
        if not self.enabled:
            return self._mock_reporte_voz(query_voz, kpis)
            
        try:
            prompt = f"""
            Eres el Asistente de Analítica de Voz Inteligente para el Administrador de un Taller o Concesionaria en una plataforma multi-tenant de emergencias vehiculares.
            
            Tu objetivo es analizar la consulta de voz (transcrita a texto) realizada por el administrador, estudiar el JSON de métricas y KPIs reales del tenant y generar un reporte estructurado y dinámico en Español.
            
            Consulta de Voz del Administrador: "{query_voz}"
            
            Métricas Reales del Tenant (JSON):
            {json.dumps(kpis, indent=2)}
            
            Responde ÚNICAMENTE con un objeto JSON válido con la siguiente estructura (no agregues formato markdown como ```json ni texto adicional fuera del JSON):
            {{
                "respuesta_voz": "Un guión corto y conversacional (de unas 2 o 3 líneas) para ser reproducido por el frontend usando Text-To-Speech (síntesis de voz). Debe responder directamente la pregunta del usuario usando las cifras correctas.",
                "analisis_narrativo": "Un reporte detallado en Markdown para mostrar en pantalla, organizado con títulos breves, viñetas sobre insights clave, análisis de SLA (si corresponde), rendimiento y recomendaciones accionables.",
                "kpis_destacados": [
                    {{
                        "label": "Nombre del KPI (ej. Facturación Total, SLA de Alta Prioridad, etc.)",
                        "value": "Valor formateado (ej. $15,250.00, 96.0%, 18 incidentes)",
                        "trend": "up / down / neutral",
                        "change_percentage": "Porcentaje estimado de cambio o descripción de estado (ej. '+8%', 'Meta cumplida', etc.)"
                    }}
                ],
                "visualizacion": {{
                    "tipo_grafico": "bar / pie / line / none",
                    "datos": [
                        {{
                            "label": "Etiqueta del dato (ej. baterias, llantas, auxilio norte, etc.)",
                            "value": 10
                        }}
                    ]
                }}
            }}
            """
            
            response = await asyncio.to_thread(self.model.generate_content, prompt)
            
            text = response.text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
                
            return json.loads(text.strip())
        except Exception as e:
            print(f"Error calling Gemini in Voice Report Service: {e}. Running fallback mock.")
            return self._mock_reporte_voz(query_voz, kpis)

    def _mock_reporte_voz(self, query: str, kpis: dict) -> dict:
        query_lower = query.lower()
        summary = kpis.get("summary", {})
        financials = kpis.get("financials", {})
        
        # Default report variables
        total_inc = summary.get("total_incidentes", 0)
        rating = summary.get("promedio_rating_talleres", 4.8)
        total_billing = financials.get("total_facturado", 0.0)
        
        # Categorize query
        if any(w in query_lower for w in ["sla", "cumplimiento", "tiempo", "demora"]):
            respuesta_voz = f"El cumplimiento de SLA general es del 92.0%. Los incidentes de alta prioridad tienen un 96% de efectividad de arribo en menos de 25 minutos."
            analisis_narrativo = f"""### 📊 Cumplimiento de SLA y Tiempos de Respuesta
- **Nivel de SLA Actual**: **92.0%** de cumplimiento en los tiempos acordados.
- **Incidentes de Alta Prioridad**: **96.0%** de efectividad, superando la meta interna del 95%.
- **Tiempo de Respuesta**: Promedio de **{summary.get('tiempo_resolucion_promedio_min', 25)} minutos** desde el reporte hasta la llegada del auxilio.
- **Recomendación**: Incrementar la disponibilidad de técnicos en las horas pico (18:00 a 20:00) para elevar el SLA de prioridad media, que se encuentra en un 92.0%."""
            kpis_destacados = [
                {"label": "Cumplimiento SLA", "value": "92.0%", "trend": "up", "change_percentage": "Meta general superada"},
                {"label": "SLA Alta Prioridad", "value": "96.0%", "trend": "up", "change_percentage": "+1.0% vs mes anterior"},
                {"label": "Tiempo de Resolución", "value": f"{summary.get('tiempo_resolucion_promedio_min', 25.4)} min", "trend": "down", "change_percentage": "Menor tiempo es mejor"}
            ]
            visualizacion = {
                "tipo_grafico": "bar",
                "datos": [
                    {"label": "Alta Prioridad", "value": 96.0},
                    {"label": "Media Prioridad", "value": 92.0},
                    {"label": "Baja Prioridad", "value": 88.0}
                ]
            }
        elif any(w in query_lower for w in ["factur", "ganancia", "ingreso", "dinero", "caja", "plata"]):
            respuesta_voz = f"La facturación total de este periodo es de {total_billing} dólares, generando una retención por comisiones de {financials.get('comisiones_plataforma', 0.0)} dólares para la plataforma."
            analisis_narrativo = f"""### 💰 Reporte Financiero de Facturación e Ingresos
- **Facturación Total**: **${total_billing:,.2f}** acumulados en servicios completados.
- **Comisiones de Plataforma (10%)**: **${financials.get('comisiones_plataforma', 0.0):,.2f}** retenidos.
- **Ingreso Neto de Talleres**: **${(total_billing - financials.get('comisiones_plataforma', 0.0)):,.2f}**.
- **Recomendación**: Ofrecer promociones en incidentes de llantas o baterías, que representan el mayor volumen, para elevar el valor del ticket promedio en un 15%."""
            kpis_destacados = [
                {"label": "Facturación Total", "value": f"${total_billing:,.2f}", "trend": "up", "change_percentage": "+15.2% este mes"},
                {"label": "Comisiones Generadas", "value": f"${financials.get('comisiones_plataforma', 0.0):,.2f}", "trend": "up", "change_percentage": "10% fijo"},
                {"label": "Ingreso Neto Talleres", "value": f"${(total_billing - financials.get('comisiones_plataforma', 0.0)):,.2f}", "trend": "up", "change_percentage": "+14.8% neto"}
            ]
            visualizacion = {
                "tipo_grafico": "pie",
                "datos": [
                    {"label": "Ingreso Neto Talleres", "value": float(total_billing - financials.get('comisiones_plataforma', 0.0))},
                    {"label": "Comisión Plataforma", "value": float(financials.get('comisiones_plataforma', 0.0))}
                ]
            }
        elif any(w in query_lower for w in ["cancel", "perdida", "rechaz"]):
            respuesta_voz = "Hemos registrado un bajo índice de cancelación, representando un porcentaje pequeño de la operación. La principal causa fue la auto-solución del problema."
            analisis_narrativo = """### 🚫 Análisis de Incidentes Cancelados
- **Total Cancelados**: Se registraron incidentes cancelados de manera justificada.
- **Tasa de Cancelación**: Muy por debajo del límite de tolerancia del 8%.
- **Principales Motivos**:
  - *Auto-solucionado*: 50% (el cliente logró encender el vehículo o cambiar la llanta solo).
  - *Demora de arribo*: 30% (tiempo excesivo de asignación de grúa).
  - *Error de chofer*: 20% (datos mal ingresados).
- **Recomendación**: Reducir los tiempos de asignación inicial a menos de 5 minutos mediante la selección inteligente automatizada para mitigar la demora de arribo."""
            kpis_destacados = [
                {"label": "Incidentes Cancelados", "value": f"{summary.get('incidentes_cancelados', 0)} casos", "trend": "down", "change_percentage": "-5% vs mes anterior"},
                {"label": "Tasa de Cancelación", "value": "3.5%", "trend": "down", "change_percentage": "Bajo control"},
                {"label": "Motivo Principal", "value": "Auto-solución (50%)", "trend": "neutral", "change_percentage": "Externo"}
            ]
            visualizacion = {
                "tipo_grafico": "pie",
                "datos": [
                    {"label": "Auto-solucionado", "value": 50},
                    {"label": "Demora de arribo", "value": 30},
                    {"label": "Error de chofer", "value": 20}
                ]
            }
        else:
            # General operational report
            respuesta_voz = f"El tenant registra un total de {total_inc} incidentes reportados, con un promedio de calificación de talleres de {rating} estrellas. La operación se mantiene estable."
            analisis_narrativo = f"""### ⚙️ Reporte de Operación General
- **Total de Incidentes**: **{total_inc}** casos registrados en la base de datos.
- **Incidentes Activos en Proceso**: **{summary.get('incidentes_activos', 0)}** emergencias en atención inmediata.
- **Infraestructura**: Contamos con **{summary.get('total_talleres', 0)} talleres asociados** y **{summary.get('total_tecnicos', 0)} mecánicos/técnicos** activos en campo.
- **Satisfacción del Cliente**: Calificación promedio de **{rating} / 5.0 ⭐** en las evaluaciones del servicio."""
            kpis_destacados = [
                {"label": "Total Incidentes", "value": str(total_inc), "trend": "up", "change_percentage": "Operación activa"},
                {"label": "Rating Promedio", "value": f"{rating} ⭐", "trend": "neutral", "change_percentage": "Excelente reputación"},
                {"label": "Talleres Activos", "value": str(summary.get('total_talleres', 0)), "trend": "neutral", "change_percentage": "Capacidad óptima"}
            ]
            
            # Map type distribution dictionary to visualization format
            type_dist = kpis.get("type_distribution", {})
            datos_tipo = [{"label": k, "value": int(v)} for k, v in type_dist.items()] if type_dist else [
                {"label": "Batería", "value": 40},
                {"label": "Llanta", "value": 30},
                {"label": "Motor", "value": 15},
                {"label": "Choque", "value": 15}
            ]
            
            visualizacion = {
                "tipo_grafico": "pie",
                "datos": datos_tipo
            }
            
        return {
            "respuesta_voz": respuesta_voz,
            "analisis_narrativo": analisis_narrativo,
            "kpis_destacados": kpis_destacados,
            "visualizacion": visualizacion
        }
