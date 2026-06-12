import json
import asyncio
from app.core.config import settings

class GeminiResumenService:
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.project_id = settings.GCP_PROJECT_ID
        import os
        has_gcp_creds = (
            os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") is not None or
            os.environ.get("K_SERVICE") is not None
        )
        self.enabled = (bool(self.api_key) or (bool(self.project_id) and has_gcp_creds)) and not getattr(settings, "DISABLE_IA", False) and not getattr(settings, "DISABLE_IA_MEDIA", False)
        self.use_vertex = not bool(self.api_key) and bool(self.project_id) and has_gcp_creds and not getattr(settings, "DISABLE_IA", False) and not getattr(settings, "DISABLE_IA_MEDIA", False)
        self.model = None
        
        if self.enabled:
            if self.use_vertex:
                try:
                    import vertexai
                    from vertexai.generative_models import GenerativeModel
                    vertexai.init(project=self.project_id, location=settings.GCP_LOCATION)
                    self.model = GenerativeModel('gemini-2.5-flash')
                    print("Gemini Resumen Service initialized via Vertex AI.")
                except Exception as e:
                    print(f"Failed to initialize Vertex AI in Resumen Service: {e}")
                    self.enabled = False
            else:
                try:
                    import google.generativeai as genai
                    genai.configure(api_key=self.api_key)
                    self.model = genai.GenerativeModel('gemini-2.5-flash')
                    print("Gemini Resumen Service initialized via AI Studio.")
                except Exception as e:
                    print(f"Failed to initialize google-generativeai package: {e}")
                    self.enabled = False

    async def generar_resumen(self, datos_incidente: dict) -> dict:
        """
        Generates a structured incident summary card.
        Input: { 'tipo_problema': str, 'prioridad': str, 'transcripcion': str, 'analisis_imagen': str, 'texto_usuario': str }
        Returns: {
            "problema_principal": str,
            "descripcion": str,
            "evidencias_clave": [str],
            "recomendacion_servicio": str,
            "nivel_urgencia": str
        }
        """
        if not self.enabled:
            return self._mock_resumen(datos_incidente)
            
        try:
            prompt = f"""
            Basándote en los siguientes datos consolidados de una emergencia vial, redacta una ficha de resumen técnico estructurada para el taller y el mecánico que atenderán el incidente.
            
            Datos Consolidados:
            - Tipo Identificado: {datos_incidente.get('tipo_problema')}
            - Prioridad: {datos_incidente.get('prioridad')}
            - Transcripción del Conductor: "{datos_incidente.get('transcripcion')}"
            - Reporte Visual de Foto: "{datos_incidente.get('analisis_imagen')}"
            - Texto Adicional del Conductor: "{datos_incidente.get('texto_usuario')}"
            
            Responde ÚNICAMENTE con un objeto JSON válido con la siguiente estructura:
            {{
                "problema_principal": "Falla o percance principal en 4 o 5 palabras",
                "descripcion": "Resumen técnico descriptivo completo del evento de unas 3 o 4 líneas",
                "evidencias_clave": ["Punto clave 1 deducido", "Punto clave 2 deducido", "Punto clave 3 deducido"],
                "recomendacion_servicio": "Recomendación de herramientas, repuestos o precauciones para el mecánico que va en camino",
                "nivel_urgencia": "Inmediato / Alta Prioridad / Estándar / Agendable"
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
            print(f"Error calling Gemini Resumen: {e}. Running fallback mock.")
            return self._mock_resumen(datos_incidente)

    def _mock_resumen(self, datos_incidente: dict) -> dict:
        tipo = datos_incidente.get('tipo_problema', 'incierto')
        prioridad = datos_incidente.get('prioridad', 'baja')
        
        # Simple templates based on the classified problem type
        if tipo == "choque":
            problema_principal = "Daño por Colisión Vehicular"
            descripcion = "El vehículo sufrió un accidente menor o choque de tránsito. El usuario reporta abolladuras en carrocería y requiere inspección de seguridad mecánica para verificar que el auto sea seguro para conducir."
            evidencias_clave = [
                "Daño visible en chasis o parachoques.",
                "Posible obstrucción o bloqueo de la calzada de tránsito.",
                "Conductor reporta dificultades técnicas tras impacto."
            ]
            recomendacion_servicio = "Llevar herramientas de enderezado rápido, luces de repuesto, cinta de embalaje reforzada para asegurar piezas y grúa si es necesario."
            nivel_urgencia = "Inmediato" if prioridad == "alta" else "Alta Prioridad"
        elif tipo == "llanta":
            problema_principal = "Neumático Pinchado o Reventado"
            descripcion = "El conductor presenta un neumático desinflado o pinchado que impide la circulación. No cuenta con rueda de repuesto o herramientas adecuadas para el recambio en el lugar."
            evidencias_clave = [
                "Llanta delantera o trasera desinflada o deformada.",
                "Ubicación en zona que requiere auxilio mecánico en el sitio."
            ]
            recomendacion_servicio = "Llevar gato hidráulico, llave de cruz y neumático de auxilio compatible o kit de reparación rápida de pinchazos."
            nivel_urgencia = "Alta Prioridad" if prioridad == "alta" else "Estándar"
        elif tipo == "batería":
            problema_principal = "Batería Descargada o Fallo Eléctrico"
            descripcion = "El motor del vehículo no reacciona al encendido. Los síntomas apuntan a una descarga de batería o una falla en el alternador/sistema de arranque eléctrico."
            evidencias_clave = [
                "El vehículo no genera chispa de encendido.",
                "El conductor reporta luces tenues o nula respuesta en panel."
            ]
            recomendacion_servicio = "Llevar arrancador portátil, cables de arranque de alto amperaje, multímetro para medir voltaje y batería de reemplazo."
            nivel_urgencia = "Estándar"
        elif tipo == "motor":
            problema_principal = "Falla de Motor / Sobrecalentamiento"
            descripcion = "El motor ha dejado de funcionar correctamente o presenta sobrecalentamiento crítico, con presencia de vapor de agua u olor a quemado emanando del compartimento motor."
            evidencias_clave = [
                "Sobrecalentamiento del motor con niveles altos en el indicador.",
                "Vapor o humo visible en la zona del capó."
            ]
            recomendacion_servicio = "Llevar refrigerante de motor, agua destilada, fusibles de repuesto, mangueras básicas y grúa para remolque si el daño es permanente."
            nivel_urgencia = "Inmediato"
        else:
            problema_principal = "Incidente Vehicular Incierto"
            descripcion = "Reporte de emergencia con síntomas mixtos o indeterminados. Se requiere una evaluación presencial detallada para precisar el tipo de daño u origen de la avería."
            evidencias_clave = [
                "Información en fotos o audios no es concluyente.",
                "Requiere contacto directo o inspección visual del técnico asignado."
            ]
            recomendacion_servicio = "Llevar escáner de diagnóstico OBD-II multifuncional, caja de herramientas generales y remolque básico por prevención."
            nivel_urgencia = "Estándar"

        return {
            "problema_principal": problema_principal,
            "descripcion": descripcion,
            "evidencias_clave": evidencias_clave,
            "recomendacion_servicio": recomendacion_servicio,
            "nivel_urgencia": nivel_urgencia
        }

gemini_resumen_service = GeminiResumenService()
