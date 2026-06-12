import sys
import os

# Add current folder to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.core.config import settings

def test_connection():
    print("Initializing Vertex AI Test...")
    print(f"Project ID: {settings.GCP_PROJECT_ID}")
    print(f"Location: {settings.GCP_LOCATION}")
    
    if not settings.GCP_PROJECT_ID:
        print("ERROR: GCP_PROJECT_ID is empty in settings/.env!")
        return

    try:
        import vertexai
        from vertexai.generative_models import GenerativeModel
        
        vertexai.init(project=settings.GCP_PROJECT_ID, location=settings.GCP_LOCATION)
        
        # We will use gemini-2.5-flash as default
        model_name = "gemini-2.5-flash"
        print(f"Loading model: {model_name}...")
        model = GenerativeModel(model_name)
        
        print("Sending test query to Vertex AI...")
        response = model.generate_content("Hola Gemini, dime en una sola frase corta de 10 palabras cómo puedes ayudar a administrar un taller mecánico.")
        
        print("\n=== SUCCESS ===")
        print("Gemini response:")
        print(response.text.strip())
        print("================\n")
    except Exception as e:
        print("\n=== VERTEX AI ERROR ===")
        print(f"Details: {e}")
        print("\nTips:")
        print("1. Did you run 'gcloud auth application-default login' on your system?")
        print("2. Have you enabled the 'Vertex AI API' in the project 'si2-uagrm' in GCP Console?")
        print("3. Check if your current logged-in Google account has permissions (Vertex AI User) in that project.")
        print("========================\n")

if __name__ == "__main__":
    test_connection()
