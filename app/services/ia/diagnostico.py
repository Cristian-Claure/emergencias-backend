import os
import asyncio
from app.core.config import settings

class GeminiDiagnosticoService:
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
                    print("Gemini Diagnostico Service initialized via Vertex AI.")
                except Exception as e:
                    print(f"Failed to initialize Vertex AI in Diagnostico Service: {e}")
                    self.enabled = False
            else:
                try:
                    import google.generativeai as genai
                    genai.configure(api_key=self.api_key)
                    self.model = genai.GenerativeModel('gemini-2.5-flash')
                    print("Gemini Diagnostico Service initialized via AI Studio.")
                except Exception as e:
                    print(f"Failed to initialize google-generativeai package: {e}")
                    self.enabled = False

    async def responder_consulta(self, mensaje_usuario: str, historial_incidentes: list) -> dict:
        """
        Responds to user questions about vehicular diagnostics or their history.
        historial_incidentes is a list of dicts:
        [
            {
                "id": str,
                "created_at": str,
                "vehiculo": str,
                "descripcion": str,
                "tipo_problema": str,
                "prioridad": str,
                "estado": str
            }
        ]
        """
        # Format the history into a string
        if not historial_incidentes:
            historial_texto = "El usuario no tiene ningún incidente previo registrado en el sistema."
        else:
            historial_texto = "Historial del cliente:\n"
            for i, inc in enumerate(historial_incidentes, 1):
                historial_texto += (
                    f"{i}. Fecha: {inc['created_at']}, Vehículo: {inc['vehiculo']}, "
                    f"Problema: {inc['tipo_problema']} ({inc['descripcion']}), "
                    f"Prioridad: {inc['prioridad']}, Estado actual: {inc['estado']}\n"
                )

        if not self.enabled or self.model is None:
            return self._heuristic_fallback(mensaje_usuario, historial_texto)

        try:
            prompt = f"""
            Eres Auxilio.AI, un asistente virtual experto en auxilio mecánico y diagnóstico automotriz integrado en la red de asistencia vial de Santa Cruz, Bolivia.
            Estás conversando con un conductor para diagnosticar un problema con su vehículo o responder dudas sobre su historial de servicios.
            
            Información del Historial de Emergencias del Conductor:
            ---
            {historial_texto}
            ---
            
            El conductor te ha escrito el siguiente mensaje:
            "{mensaje_usuario}"
            
            Instrucciones para responder:
            1. Responde de forma sutil, concisa (máximo 3 párrafos cortos) y profesional.
            2. Si el conductor te pregunta sobre su historial de incidentes/emergencias o fallas pasadas, haz referencia al historial provisto arriba de forma amigable (menciona fechas, tipos de incidentes, estados, etc.). Si no tiene historial, explícale que no se registran incidentes pasados en su cuenta.
            3. Si el conductor describe un problema actual con su auto (calentamiento, llanta pinchada, batería descargada, ruidos, etc.), ofrécele un pre-diagnóstico sutil y sugerencias útiles de seguridad y mecánica (ej. "revisa el nivel de refrigerante", "no abras el radiador caliente", "estaciónate en un lugar seguro").
            4. Sé muy claro y menciona sutilmente que eres un asistente de Inteligencia Artificial (Gemini) integrado en Auxilio.AI para que note que la IA funciona correctamente en Google Cloud.
            5. Utiliza términos bolivianos o tono local de manera sutil si es pertinente (ej. "segundo anillo", "Bs.", "trancadera", "Santa Cruz"), y sé extremadamente servicial.
            """
            
            response = await asyncio.to_thread(self.model.generate_content, prompt)
            respuesta_texto = response.text.strip()
            
            return {
                "respuesta": respuesta_texto,
                "usó_ia": True,
                "proveedor": "Vertex AI (Google Cloud)" if self.use_vertex else "Gemini AI Studio"
            }
        except Exception as e:
            print(f"Error calling Gemini in Diagnostico Service: {e}. Running fallback.")
            return self._heuristic_fallback(mensaje_usuario, historial_texto, error_msg=str(e))

    def _heuristic_fallback(self, mensaje_usuario: str, historial_texto: str, error_msg: str = "") -> dict:
        msg_lower = mensaje_usuario.lower()
        
        historial_resumen = "No registras ningún auxilio previo en el sistema." if "no tiene" in historial_texto.lower() else "Tienes incidentes registrados en tu cuenta."
        
        # Build a friendly diagnostic template
        if "historial" in msg_lower or "emergencia" in msg_lower or "servicios" in msg_lower or "pasado" in msg_lower:
            respuesta = (
                f"Hola. Detecto que estás consultando tu historial. {historial_resumen} "
                "Actualmente me encuentro operando bajo el motor heurístico local del servidor.\n\n"
                "Si esperabas ver tus reportes, recuerda que puedes revisarlos en la sección de historial "
                "del panel principal. ¿Hay algo más en lo que pueda asistirte con tu vehículo?"
            )
        elif any(w in msg_lower for w in ["bateria", "corriente", "cables", "arranca", "descargada"]):
            respuesta = (
                "Hola. Entiendo que tu vehículo tiene problemas para arrancar o con la batería. "
                "Te sugiero verificar si las luces del tablero encienden. Si no es así, lo más probable es "
                "que necesites pasar corriente con cables auxiliares o solicitar un reemplazo de batería.\n\n"
                "Por tu seguridad, colócate a un lado de la vía y enciende las luces de parqueo. "
                "Recuerda que puedes presionar 'Reportar Emergencia' en el panel de Auxilio.AI."
            )
        elif any(w in msg_lower for w in ["llanta", "pinchada", "reventada", "rueda"]):
            respuesta = (
                "Hola. Si tienes una llanta pinchada o reventada, te sugerimos estacionar el vehículo "
                "en una superficie plana y segura, alejada del tráfico de Santa Cruz.\n\n"
                "Asegúrate de colocar los triángulos de seguridad y poner el freno de mano. Si tienes la llanta de auxilio "
                "y herramientas, puedes proceder con cuidado. Si no, solicita ayuda desde nuestra consola reportando una emergencia."
            )
        elif any(w in msg_lower for w in ["motor", "humo", "calienta", "temperatura", "hervir"]):
            respuesta = (
                "Hola. Si el motor está recalentando o sale humo, por favor detén el vehículo de inmediato en un lugar seguro. "
                "No intentes abrir la tapa del radiador mientras esté caliente, ya que el vapor a presión podría causar quemaduras graves.\n\n"
                "Espera a que la temperatura disminuya y verifica el nivel de refrigerante. Si es necesario, pide una grúa o auxilio mecánico en Auxilio.AI."
            )
        else:
            respuesta = (
                "Hola. Recibo tu consulta técnica. Actualmente el motor de Inteligencia Artificial (Gemini) se encuentra temporalmente "
                "inactivo o simulado, por lo que te asisto con mi motor de diagnóstico local.\n\n"
                "Para problemas de batería, llantas pinchadas o sobrecalentamiento, recuerda reportar el incidente desde la consola principal "
                "para que un taller de la red de Auxilio.AI en Santa Cruz acuda en tu ayuda de inmediato."
            )
            
        if error_msg:
            respuesta += f"\n\n*(Nota técnica del sistema: fallback activo debido al error: {error_msg})*"

        return {
            "respuesta": respuesta,
            "usó_ia": False,
            "proveedor": "Motor Heurístico Local (Fallback)"
        }

gemini_diagnostico_service = GeminiDiagnosticoService()
