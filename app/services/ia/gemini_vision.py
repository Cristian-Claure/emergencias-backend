import os
import json
import httpx
import asyncio
from app.core.config import settings

class GeminiVisionService:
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
                    print("Gemini Vision Service initialized via Vertex AI.")
                except Exception as e:
                    print(f"Failed to initialize Vertex AI in Vision Service: {e}")
                    self.enabled = False
            else:
                try:
                    import google.generativeai as genai
                    genai.configure(api_key=self.api_key)
                    self.model = genai.GenerativeModel('gemini-2.5-flash')
                    print("Gemini Vision Service initialized via AI Studio.")
                except Exception as e:
                    print(f"Failed to initialize google-generativeai package: {e}")
                    self.enabled = False

    async def analyze_image(self, image_url: str) -> dict:
        """
        Analyzes the vehicle damage from the image.
        Returns: { 'daños_visibles': str, 'severidad': 'alta'|'media'|'baja', 'tipo_probable': 'batería'|'llanta'|'choque'|'motor'|'otro' }
        """
        if not self.enabled:
            return self._mock_analysis(image_url)
            
        try:
            image_data = await self._get_image_bytes(image_url)
            if not image_data:
                return self._mock_analysis(image_url)
                
            bytes_content, mime_type = image_data
            
            prompt = """
            Analiza esta imagen de una emergencia vehicular. Determina los daños visibles, la severidad del problema (alta, media, baja) y el tipo probable de falla (batería, llanta, choque, motor, otro).
            Responde ÚNICAMENTE con un objeto JSON válido con la siguiente estructura:
            {
                "daños_visibles": "Descripción detallada de los daños físicos visibles",
                "severidad": "alta/media/baba",
                "tipo_probable": "batería/llanta/choque/motor/otro"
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
            
            # Extract JSON from response
            text = response.text.strip()
            # Clean possible markdown formatting
            if text.startswith("```json"):
                text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
            
            return json.loads(text.strip())
        except Exception as e:
            print(f"Error calling Gemini Vision: {e}. Running fallback mock.")
            return self._mock_analysis(image_url)

    async def _get_image_bytes(self, image_url: str):
        # 0. Check GCS bucket direct retrieval via storage_service (to avoid 403 Forbidden on private buckets)
        from app.core.storage import storage_service
        gcs_content = await storage_service.download_file_bytes(image_url)
        if gcs_content:
            mime = "image/jpeg"
            if ".png" in image_url.lower():
                mime = "image/png"
            elif ".webp" in image_url.lower():
                mime = "image/webp"
            return gcs_content, mime

        # Local upload file check
        if image_url.startswith("/static/uploads/"):
            filename = os.path.basename(image_url)
            local_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../static/uploads", filename))
            if os.path.exists(local_path):
                with open(local_path, "rb") as f:
                    content = f.read()
                # Guess mime type
                mime = "image/jpeg"
                if filename.endswith(".png"):
                    mime = "image/png"
                elif filename.endswith(".webp"):
                    mime = "image/webp"
                return content, mime
            return None
        
        # Remote GCS file
        try:
            async with httpx.AsyncClient() as client:
                res = await client.get(image_url, timeout=10.0)
                if res.status_code == 200:
                    mime = res.headers.get("content-type", "image/jpeg")
                    return res.content, mime
        except Exception as e:
            print(f"Error fetching remote image: {e}")
        return None

    def _mock_analysis(self, image_url: str) -> dict:
        # Simple heuristic based on filename or a default mock
        tipo_probable = "choque"
        daños_visibles = "Evidencia fotográfica de colisión en parachoques frontal con hendiduras visibles y faro derecho roto."
        severidad = "media"
        
        if "llanta" in image_url.lower():
            tipo_probable = "llanta"
            daños_visibles = "Llanta desinflada o pinchada con deformación visible."
        elif "bateria" in image_url.lower() or "bateria" in daños_visibles:
            tipo_probable = "batería"
            daños_visibles = "Capó abierto. Cables de puente conectados a batería."
            severidad = "baja"
        elif "motor" in image_url.lower():
            tipo_probable = "motor"
            daños_visibles = "Humo saliendo del compartimento del motor, sobrecalentamiento evidente."
            severidad = "alta"

        return {
            "daños_visibles": daños_visibles,
            "severidad": severidad,
            "tipo_probable": tipo_probable
        }

gemini_vision_service = GeminiVisionService()
