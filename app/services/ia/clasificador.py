import json
import asyncio
from app.core.config import settings

class GeminiClasificadorService:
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
                    print("Gemini Clasificador Service initialized via Vertex AI.")
                except Exception as e:
                    print(f"Failed to initialize Vertex AI in Classifier Service: {e}")
                    self.enabled = False
            else:
                try:
                    import google.generativeai as genai
                    genai.configure(api_key=self.api_key)
                    self.model = genai.GenerativeModel('gemini-2.5-flash')
                    print("Gemini Clasificador Service initialized via AI Studio.")
                except Exception as e:
                    print(f"Failed to initialize google-generativeai package: {e}")
                    self.enabled = False

    async def clasificar_y_resumir_todo(self, texto_usuario: str, image_urls: list) -> dict:
        """
        Runs a single unified Gemini call to analyze image, classify and summarize the incident at once.
        Returns: A dict with all vision, classification, and summary keys.
        """
        if not self.enabled or self.model is None:
            return self._unified_heuristic_fallback(texto_usuario, image_urls)

        try:
            prompt = f"""
            Eres Auxilio.AI, un asistente experto de IA integrado en la red de asistencia vial de Santa Cruz, Bolivia.
            Tu tarea es realizar un análisis consolidado del incidente vehicular reportado en UN SOLO PASO.
            
            Datos del reporte:
            - Descripción del usuario: "{texto_usuario}"
            - Evidencia visual: Se adjunta la imagen del vehículo (si está disponible).
            
            Debes analizar la imagen (si se provee) y el texto para determinar la categoría del problema, prioridad, confianza, justificación y producir una ficha de resumen técnico estructurada para el taller.
            
            Clasificaciones permitidas:
            - tipo_problema: "batería", "llanta", "choque", "motor", "incierto", o "otro"
            - prioridad: "alta" (riesgo de vida, colisión fuerte, motor encendido en llamas/humo espeso), "media" (llanta reventada en autopista, colisión leve bloqueando paso) o "baja" (batería descargada, llanta pinchada en garaje)
            - confianza: número de 0.0 a 1.0.
            
            Responde ÚNICAMENTE con un objeto JSON válido con la siguiente estructura exacta:
            {{
                "daños_visibles": "Descripción física de los daños visibles en la foto (indica 'No se proporcionó imagen' si no hay foto)",
                "tipo_problema": "batería/llanta/choque/motor/incierto/otro",
                "prioridad": "alta/media/baja",
                "confianza": 0.00,
                "justificacion": "Explicación del diagnóstico",
                "problema_principal": "Falla o percance principal en 4 o 5 palabras",
                "descripcion": "Resumen técnico descriptivo completo del evento de unas 3 o 4 líneas",
                "evidencias_clave": ["Punto clave 1", "Punto clave 2", "Punto clave 3"],
                "recomendacion_servicio": "Herramientas, repuestos o precauciones para el mecánico",
                "nivel_urgencia": "Inmediato / Alta Prioridad / Estándar / Agendable"
            }}
            """
            
            parts = [prompt]
            if image_urls:
                from app.services.ia.gemini_vision import gemini_vision_service
                try:
                    img_data = await gemini_vision_service._get_image_bytes(image_urls[0])
                    if img_data:
                        bytes_content, mime_type = img_data
                        if self.use_vertex:
                            from vertexai.generative_models import Part
                            part = Part.from_data(data=bytes_content, mime_type=mime_type)
                            parts.append(part)
                        else:
                            parts.append({
                                "mime_type": mime_type,
                                "data": bytes_content
                            })
                except Exception as ex:
                    print(f"Error fetching image bytes in unified analysis: {ex}")

            response = await asyncio.to_thread(self.model.generate_content, parts)
            
            text = response.text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
                
            return json.loads(text.strip())
        except Exception as e:
            print(f"Error in Gemini Unified Analyzer: {e}. Running fallback.")
            return self._unified_heuristic_fallback(texto_usuario, image_urls, error_msg=str(e))

    def _unified_heuristic_fallback(self, texto_usuario: str, image_urls: list, error_msg: str = "") -> dict:
        full_text = f"{texto_usuario}".lower()
        
        tipo = "incierto"
        prioridad = "baja"
        confianza = 0.85
        justificacion = "Clasificación automática local mediante análisis de palabras clave en el reporte."
        
        if any(w in full_text for w in ["choque", "accidente", "colision", "impacto", "chocado", "parachoques", "golpe"]):
            tipo = "choque"
            prioridad = "alta" if any(w in full_text for w in ["grave", "fuerte", "herido", "sangre"]) else "media"
            justificacion = "Se detectaron palabras clave asociadas a colisión vehicular."
        elif any(w in full_text for w in ["llanta", "pinchada", "reventada", "rueda", "neumatico", "bache"]):
            tipo = "llanta"
            prioridad = "media" if any(w in full_text for w in ["rapida", "autopista", "carretera"]) else "baja"
            justificacion = "El reporte indica un problema mecánico con los neumáticos."
        elif any(w in full_text for w in ["bateria", "corriente", "cables", "arranca", "descargada", "alternador"]):
            tipo = "batería"
            prioridad = "baja"
            justificacion = "El vehículo no arranca y se sospecha una pérdida de carga en la batería."
        elif any(w in full_text for w in ["motor", "humo", "vapor", "calentamiento", "temperatura", "quemado", "aceite"]):
            tipo = "motor"
            prioridad = "alta" if "fuego" in full_text or "humo" in full_text else "media"
            justificacion = "Se reportan fallos críticos de motor o sobrecalentamiento."
            
        if tipo == "incierto":
            confianza = 0.45
            prioridad = "baja"
            justificacion = "No se encontraron palabras clave claras. Asignación manual requerida."
            
        daños_visibles = "No se proporcionó imagen para análisis visual."
        if image_urls:
            daños_visibles = f"Se recibió imagen ({len(image_urls)} archivo(s)). Daños detectados heurísticamente consistentes con: {tipo}."
            
        if error_msg:
            justificacion += f" *(Fallback activo por error: {error_msg})*"

        # Summary mocks based on tipo
        if tipo == "choque":
            problema_principal = "Daño por Colisión Vehicular"
            descripcion = "El vehículo sufrió un accidente menor o choque de tránsito. El usuario reporta abolladuras en carrocería y requiere inspección de seguridad mecánica para verificar que el auto sea seguro para conducir."
            evidencias_clave = ["Daño visible en chasis o parachoques.", "Posible obstrucción del tráfico.", "Conductor solicita asistencia tras impacto."]
            recomendacion_servicio = "Llevar herramientas de enderezado rápido, luces de repuesto, cinta de embalaje de seguridad y grúa si es necesario."
            nivel_urgencia = "Inmediato" if prioridad == "alta" else "Alta Prioridad"
        elif tipo == "llanta":
            problema_principal = "Neumático Pinchado o Reventado"
            descripcion = "El conductor presenta un neumático desinflado o pinchado que impide la circulación. No cuenta con rueda de repuesto o herramientas adecuadas para el recambio en el lugar."
            evidencias_clave = ["Llanta desinflada o deformada.", "Ubicación en zona que requiere auxilio mecánico en el sitio."]
            recomendacion_servicio = "Llevar gato hidráulico, llave de cruz y neumático de auxilio compatible o kit de reparación rápida de pinchazos."
            nivel_urgencia = "Alta Prioridad" if prioridad == "alta" else "Estándar"
        elif tipo == "batería":
            problema_principal = "Batería Descargada o Fallo Eléctrico"
            descripcion = "El motor del vehículo no reacciona al encendido. Los síntomas apuntan a una descarga de batería o una falla en el alternador/sistema de arranque eléctrico."
            evidencias_clave = ["El vehículo no genera chispa de encendido.", "El conductor reporta luces tenues o nula respuesta en panel."]
            recomendacion_servicio = "Llevar arrancador portátil, cables de arranque de alto amperaje, multímetro para medir voltaje y batería de reemplazo."
            nivel_urgencia = "Estándar"
        elif tipo == "motor":
            problema_principal = "Falla de Motor / Sobrecalentamiento"
            descripcion = "El motor ha dejado de funcionar correctamente o presenta sobrecalentamiento crítico, con presencia de vapor de agua u olor a quemado emanando del compartimento motor."
            evidencias_clave = ["Sobrecalentamiento del motor con niveles altos en el indicador.", "Vapor o humo visible en la zona del capó."]
            recomendacion_servicio = "Llevar refrigerante de motor, agua destilada, fusibles de repuesto, mangueras básicas y grúa para remolque si el daño es permanente."
            nivel_urgencia = "Inmediato"
        else:
            problema_principal = "Incidente Vehicular Incierto"
            descripcion = "Reporte de emergencia con síntomas mixtos o indeterminados. Se requiere una evaluación presencial detallada para precisar el tipo de daño u origen de la avería."
            evidencias_clave = ["Información no concluyente.", "Requiere contacto directo o inspección visual del técnico asignado."]
            recomendacion_servicio = "Llevar escáner de diagnóstico OBD-II multifuncional, caja de herramientas generales y remolque básico por prevención."
            nivel_urgencia = "Estándar"

        return {
            "daños_visibles": daños_visibles,
            "tipo_problema": tipo,
            "prioridad": prioridad,
            "confianza": confianza,
            "justificacion": justificacion,
            "problema_principal": problema_principal,
            "descripcion": descripcion,
            "evidencias_clave": evidencias_clave,
            "recomendacion_servicio": recomendacion_servicio,
            "nivel_urgencia": nivel_urgencia
        }

    async def clasificar_incidente(self, transcripcion: str, analisis_imagen: str, texto_usuario: str) -> dict:
        """
        Classifies the incident based on transcriptions, image analysis, and user text.
        Returns: { 'tipo_problema': str, 'prioridad': 'alta'|'media'|'baja', 'confianza': float, 'justificacion': str }
        """
        if not self.enabled:
            return self._heuristic_classification(transcripcion, analisis_imagen, texto_usuario)
            
        try:
            prompt = f"""
            Analiza las siguientes evidencias de un incidente vehicular e identifica la categoría del problema, la prioridad y el nivel de confianza de tu diagnóstico.
            
            Evidencias recibidas:
            - Transcripción del audio del usuario: "{transcripcion}"
            - Análisis visual del daño en la foto: "{analisis_imagen}"
            - Texto descriptivo escrito por el usuario: "{texto_usuario}"
            
            Debes clasificar el incidente estrictamente dentro de estas opciones:
            - tipo_problema: "batería", "llanta", "choque", "motor", "incierto", o "otro"
            - prioridad: "alta" (riesgo de vida, colisión fuerte, motor encendido en llamas/humo espeso), "media" (llanta reventada en autopista, colisión leve bloqueando paso) o "baja" (batería descargada, llanta pinchada en garaje)
            - confianza: un número decimal de 0.0 a 1.0 que mida la certeza de tu clasificación. Si los datos son muy contradictorios o insuficientes, asigna menos de 0.6.
            
            Responde ÚNICAMENTE con un objeto JSON válido con la siguiente estructura:
            {{
                "tipo_problema": "batería/llanta/choque/motor/incierto/otro",
                "prioridad": "alta/media/baja",
                "confianza": 0.00,
                "justificacion": "Explicación detallada del porqué de la decisión basada en las evidencias provistas"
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
            print(f"Error calling Gemini Clasificador: {e}. Running fallback mock.")
            return self._heuristic_classification(transcripcion, analisis_imagen, texto_usuario)

    def _heuristic_classification(self, transcripcion: str, analisis_imagen: str, texto_usuario: str) -> dict:
        # Standardize search string
        full_text = f"{transcripcion} {analisis_imagen} {texto_usuario}".lower()
        
        tipo = "incierto"
        prioridad = "baja"
        confianza = 0.85
        justificacion = "Clasificación automática local mediante análisis de palabras clave en el reporte."
        
        # Categorization logic
        if any(w in full_text for w in ["choque", "accidente", "colision", "impacto", "chocado", "parachoques", "golpe"]):
            tipo = "choque"
            prioridad = "alta" if "grave" in full_text or "fuerte" in full_text or "herido" in full_text else "media"
            justificacion = "Se detectaron palabras clave asociadas a colisión vehicular y daños estructurales en las evidencias."
        elif any(w in full_text for w in ["llanta", "pinchada", "reventada", "rueda", "neumatico", "bache"]):
            tipo = "llanta"
            prioridad = "media" if "vía rápida" in full_text or "autopista" in full_text else "baja"
            justificacion = "El reporte indica un problema mecánico con los neumáticos o ruedas del vehículo."
        elif any(w in full_text for w in ["bateria", "corriente", "cables", "arranca", "descargada", "alternador"]):
            tipo = "batería"
            prioridad = "baja"
            justificacion = "El vehículo no arranca y se sospecha una pérdida de carga en la batería o falla eléctrica simple."
        elif any(w in full_text for w in ["motor", "humo", "vapor", "calentamiento", "temperatura", "quemado", "aceite"]):
            tipo = "motor"
            prioridad = "alta" if "fuego" in full_text or "humo" in full_text else "media"
            justificacion = "Se reportan fallos críticos de motor, sobrecalentamiento o emisiones inusuales de vapor/humo."
            
        # If no clear keywords, reduce confidence and mark uncertain
        if tipo == "incierto":
            confianza = 0.45
            prioridad = "baja"
            justificacion = "Las evidencias textuales y visuales no contienen palabras clave claras para una clasificación precisa. Se requiere inspección y asignación manual."
            
        return {
            "tipo_problema": tipo,
            "prioridad": prioridad,
            "confianza": confianza,
            "justificacion": justificacion
        }

gemini_clasificador_service = GeminiClasificadorService()
