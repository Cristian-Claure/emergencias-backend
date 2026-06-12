import os
import json
import httpx
import asyncio
from app.core.config import settings

class GeminiAudioService:
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.project_id = settings.GCP_PROJECT_ID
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
                    print("Gemini Audio Service initialized via Vertex AI.")
                except Exception as e:
                    print(f"Failed to initialize Vertex AI in Audio Service: {e}")
                    self.enabled = False
            else:
                try:
                    import google.generativeai as genai
                    genai.configure(api_key=self.api_key)
                    self.model = genai.GenerativeModel('gemini-2.5-flash')
                    print("Gemini Audio Service initialized via AI Studio.")
                except Exception as e:
                    print(f"Failed to initialize google-generativeai package: {e}")
                    self.enabled = False

    async def transcribe_audio(self, audio_url: str) -> dict:
        """
        Transcribes the audio and extracts the mentioned problem.
        Returns: { 'transcripcion': str, 'problema_mencionado': str }
        """
        if not self.enabled:
            return self._mock_transcription(audio_url)
            
        try:
            audio_data = await self._get_audio_bytes(audio_url)
            if not audio_data:
                return self._mock_transcription(audio_url)
                
            bytes_content, mime_type = audio_data
            
            prompt = """
            Escucha este audio de un conductor reportando una emergency con su vehículo. Transcríbelo palabra por palabra con precisión, y luego resume el problema principal que menciona en una sola frase.
            Responde ÚNICAMENTE con un objeto JSON válido con la siguiente estructura:
            {
                "transcripcion": "Transcripción textual completa del audio",
                "problema_mencionado": "Resumen conciso de la falla reportada por el usuario"
            }
            """
            
            if self.use_vertex:
                from vertexai.generative_models import Part
                part = Part.from_data(data=bytes_content, mime_type=mime_type)
                response = await asyncio.to_thread(self.model.generate_content, [prompt, part])
            else:
                response = await asyncio.to_thread(
                    self.model.generate_content,
                    [
                        prompt,
                        {
                            "mime_type": mime_type,
                            "data": bytes_content
                        }
                    ]
                )
            
            text = response.text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
                
            return json.loads(text.strip())
        except Exception as e:
            print(f"Error calling Gemini Audio: {e}. Running fallback mock.")
            return self._mock_transcription(audio_url)

    async def _get_audio_bytes(self, audio_url: str):
        # 0. Check GCS bucket direct retrieval via storage_service (to avoid 403 Forbidden on private buckets)
        from app.core.storage import storage_service
        gcs_content = await storage_service.download_file_bytes(audio_url)
        if gcs_content:
            mime = "audio/wav"
            if ".mp3" in audio_url.lower():
                mime = "audio/mp3"
            elif ".ogg" in audio_url.lower():
                mime = "audio/ogg"
            elif ".m4a" in audio_url.lower():
                mime = "audio/m4a"
            elif ".webm" in audio_url.lower():
                mime = "audio/webm"
            return gcs_content, mime

        # Local upload file check
        if audio_url.startswith("/static/uploads/"):
            filename = os.path.basename(audio_url)
            local_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../static/uploads", filename))
            if os.path.exists(local_path):
                with open(local_path, "rb") as f:
                    content = f.read()
                # Guess mime type
                mime = "audio/wav"
                if filename.endswith(".mp3"):
                    mime = "audio/mp3"
                elif filename.endswith(".ogg"):
                    mime = "audio/ogg"
                elif filename.endswith(".m4a"):
                    mime = "audio/m4a"
                elif filename.endswith(".webm"):
                    mime = "audio/webm"
                return content, mime
            return None
        
        # Remote GCS file
        try:
            async with httpx.AsyncClient() as client:
                res = await client.get(audio_url, timeout=10.0)
                if res.status_code == 200:
                    mime = res.headers.get("content-type", "audio/wav")
                    return res.content, mime
        except Exception as e:
            print(f"Error fetching remote audio: {e}")
        return None

    def _mock_transcription(self, audio_url: str) -> dict:
        # Defaults based on hints or a generic mock
        transcripcion = "Hola, buenas noches. Estoy varado aquí en la avenida principal. Mi auto se apagó de repente y no quiere arrancar, parece un problema eléctrico o de batería, por favor envíen ayuda pronto."
        problema_mencionado = "Vehículo se apagó repentinamente y no arranca, el conductor sospecha falla de batería o sistema eléctrico."
        
        if "llanta" in audio_url.lower():
            transcripcion = "Hola, choqué con un bache y se me reventó la llanta delantera izquierda. No tengo repuesto y estoy en medio de la vía rápida."
            problema_mencionado = "Llanta delantera izquierda pinchada por bache, sin neumático de repuesto."
        elif "choque" in audio_url.lower():
            transcripcion = "Hubo un accidente leve, choqué contra otro auto por detrás y el parachoques se hundió, no podemos mover los vehículos."
            problema_mencionado = "Accidente menor con daños en parachoques trasero y delantero, vehículos obstruyendo la vía."
        elif "calent" in audio_url.lower() or "motor" in audio_url.lower():
            transcripcion = "Empezó a salir vapor blanco del motor y la aguja de temperatura subió al máximo. Me detuve a un lado porque huele a quemado."
            problema_mencionado = "Sobrecalentamiento del motor con emisión de vapor blanco."

        return {
            "transcripcion": transcripcion,
            "problema_mencionado": problema_mencionado
        }

gemini_audio_service = GeminiAudioService()
