import sys
import os
import asyncio
from sqlalchemy import text
from google.cloud import storage
import vertexai
from vertexai.generative_models import GenerativeModel

# Add current folder to path to allow importing app modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.core.config import settings
from app.core.database import engine

async def test_database():
    print("\n🔍 PROBANDO BASE DE DATOS (Cloud SQL PostgreSQL)...")
    print(f"DATABASE_URL configurada: {settings.DATABASE_URL}")
    
    try:
        async with engine.connect() as conn:
            # 1. Test basic connection and select 1
            result = await conn.execute(text("SELECT 1"))
            val = result.scalar()
            if val == 1:
                print("✅ Conexión básica de base de datos establecida.")
            
            # 2. Check if PostGIS extension is installed
            try:
                gis_result = await conn.execute(text("SELECT postgis_full_version();"))
                gis_val = gis_result.scalar()
                print(f"✅ PostGIS está habilitado: {gis_val[:100]}...")
            except Exception as gis_err:
                print(f"❌ Error al consultar PostGIS: {gis_err}")
                print("💡 ¿Seguro que habilitaste postgis ejecutando 'CREATE EXTENSION IF NOT EXISTS postgis;'?")
                
    except Exception as e:
        print(f"❌ Error de conexión a la Base de Datos: {e}")
        print("💡 Sugerencias:")
        print("1. Verifica tu DATABASE_URL en el archivo .env")
        print("2. Si estás corriendo localmente, asegúrate de estar ejecutando el 'Cloud SQL Auth Proxy'")

def test_storage():
    print("\n🔍 PROBANDO ALMACENAMIENTO (Google Cloud Storage)...")
    bucket_name = settings.GCS_BUCKET_NAME
    print(f"Bucket configurado: {bucket_name}")
    
    if not bucket_name:
        print("❌ Error: GCS_BUCKET_NAME no está definido en las configuraciones/.env")
        return

    try:
        # If credentials file path is set, use it
        if settings.GOOGLE_APPLICATION_CREDENTIALS:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = settings.GOOGLE_APPLICATION_CREDENTIALS
            print(f"Ubicación de credenciales: {settings.GOOGLE_APPLICATION_CREDENTIALS}")
        
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        
        if bucket.exists():
            print(f"✅ ¡El bucket '{bucket_name}' existe y es accesible!")
            # Check write permissions by uploading a small test text
            try:
                blob = bucket.blob("test_probe.txt")
                blob.upload_from_string("GCP Connection Probe OK", content_type="text/plain")
                print("✅ Prueba de escritura en bucket GCS exitosa (test_probe.txt subido).")
                
                # Clean up test blob
                blob.delete()
                print("✅ Prueba de eliminación en GCS exitosa.")
            except Exception as write_err:
                print(f"❌ Error de escritura en GCS Bucket: {write_err}")
        else:
            print(f"⚠️ El bucket '{bucket_name}' no existe en este proyecto.")
            print("Intentando crearlo...")
            try:
                client.create_bucket(bucket_name, location=settings.GCP_LOCATION)
                print(f"✅ Bucket creado con éxito en la región: {settings.GCP_LOCATION}")
            except Exception as create_err:
                print(f"❌ No se pudo crear el bucket automáticamente: {create_err}")
                print("💡 Asegúrate de que el bucket tenga un nombre globalmente único y tengas permisos Storage Admin.")
                
    except Exception as e:
        print(f"❌ Error al conectar a Google Cloud Storage: {e}")
        print("💡 Sugerencias:")
        print("1. Verifica que hayas iniciado sesión con 'gcloud auth application-default login'.")
        print("2. Verifica que las credenciales tengan permisos en Cloud Storage.")

def test_vertex_ai():
    print("\n🔍 PROBANDO INTELIGENCIA ARTIFICIAL (Vertex AI / Gemini)...")
    print(f"Project ID: {settings.GCP_PROJECT_ID}")
    print(f"Location: {settings.GCP_LOCATION}")
    
    if not settings.GCP_PROJECT_ID:
        print("❌ Error: GCP_PROJECT_ID no está configurado en settings/.env")
        return

    try:
        vertexai.init(project=settings.GCP_PROJECT_ID, location=settings.GCP_LOCATION)
        
        # We will use gemini-2.5-flash as default
        model_name = "gemini-2.5-flash"
        print(f"Cargando modelo: {model_name}...")
        model = GenerativeModel(model_name)
        
        print("Enviando prompt de prueba a Gemini...")
        response = model.generate_content("Hola Gemini, responde con una sola palabra: 'Conectado'.")
        
        print(f"✅ Respuesta de Gemini: '{response.text.strip()}'")
        print("✅ Servicio de IA (Vertex AI) configurado y funcional.")
    except Exception as e:
        print(f"❌ Error en Vertex AI / Gemini: {e}")
        print("💡 Sugerencias:")
        print("1. Asegúrate de haber habilitado la 'Vertex AI API' en el proyecto 'si2-uagrm' en GCP Console.")
        print("2. Asegúrate de que tu cuenta tenga el rol de 'Vertex AI User' en el proyecto.")

async def main():
    print("==================================================")
    print("      SISTEMA DE VERIFICACIÓN DE SERVICIOS GCP    ")
    print("==================================================")
    
    # Run Database Tests
    await test_database()
    
    # Run Storage Tests
    test_storage()
    
    # Run Vertex AI Tests
    test_vertex_ai()
    
    print("\n==================================================")
    print("            FIN DE LA VERIFICACIÓN                ")
    print("==================================================")

if __name__ == "__main__":
    asyncio.run(main())
