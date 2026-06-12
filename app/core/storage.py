import os
import uuid
import shutil
from fastapi import UploadFile
from app.core.config import settings

class StorageService:
    def __init__(self):
        self.bucket_name = settings.GCS_BUCKET_NAME
        self.use_gcs = False
        self.client = None
        self.bucket = None
        
        # Try initializing Google Cloud Storage if credentials and bucket are present
        if self.bucket_name:
            try:
                from google.cloud import storage
                # If credentials file path is set, use it
                if settings.GOOGLE_APPLICATION_CREDENTIALS:
                    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = settings.GOOGLE_APPLICATION_CREDENTIALS
                
                self.client = storage.Client()
                self.bucket = self.client.bucket(self.bucket_name)
                self.use_gcs = True
                
                # Check if bucket exists, if not try to create it
                try:
                    if not self.bucket.exists():
                        print(f"Bucket {self.bucket_name} does not exist. Trying to create it...")
                        self.bucket = self.client.create_bucket(self.bucket_name, location=settings.GCP_LOCATION)
                        print(f"Successfully created GCS bucket: {self.bucket_name}")
                except Exception as bucket_err:
                    print(f"Could not verify/create GCS bucket {self.bucket_name}: {bucket_err}")
                
                print(f"GCS Storage Service initialized using bucket: {self.bucket_name}")
            except Exception as e:
                print(f"Could not initialize GCS client, falling back to local file storage. Error: {e}")
        
        # Create a local upload directory if not exists, always available as a fallback
        self.local_upload_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../..", "static", "uploads"))
        os.makedirs(self.local_upload_dir, exist_ok=True)
        if not self.use_gcs:
            print(f"Local storage fallback initialized at: {self.local_upload_dir}")

    async def upload_file(self, file: UploadFile, folder: str = "evidencias") -> str:
        try:
            import asyncio
            # Generate unique filename
            ext = os.path.splitext(file.filename)[1] if file.filename else ""
            filename = f"{folder}/{uuid.uuid4()}{ext}"
            
            if self.use_gcs and self.bucket:
                try:
                    blob = self.bucket.blob(filename)
                    # Rewind file to start (non-blocking)
                    await asyncio.to_thread(file.file.seek, 0)
                    
                    # Upload in threadpool (non-blocking)
                    await asyncio.to_thread(blob.upload_from_file, file.file, content_type=file.content_type)
                    
                    # Try to make blob public so it is readable from the frontend
                    try:
                        await asyncio.to_thread(blob.make_public)
                    except Exception as acl_err:
                        print(f"Could not make blob public (might be uniform bucket-level access): {acl_err}")
                    
                    return blob.public_url
                except Exception as e:
                    print(f"GCS Upload failed, falling back to local storage: {e}")
                    # fallback continues below
            
            # Local Storage Fallback
            local_path = os.path.join(self.local_upload_dir, filename.replace("/", "_"))
            try:
                await asyncio.to_thread(file.file.seek, 0)
                
                def _write_local():
                    with open(local_path, "wb") as buffer:
                        shutil.copyfileobj(file.file, buffer)
                
                await asyncio.to_thread(_write_local)
                
                # Return URL relative to backend
                return f"/static/uploads/{os.path.basename(local_path)}"
            except Exception as local_err:
                print(f"Local storage fallback failed: {local_err}")
                return f"/static/uploads/error_fallback{ext}"
        except Exception as outer_err:
            print(f"Unexpected outer error in storage upload: {outer_err}")
            return "/static/uploads/error_fallback.jpg"

    async def download_file_bytes(self, url: str) -> bytes:
        if self.use_gcs and self.bucket and f"/{self.bucket_name}/" in url:
            try:
                parts = url.split(f"/{self.bucket_name}/")
                if len(parts) > 1:
                    blob_name = parts[1]
                    blob_name = blob_name.split("?")[0].split("#")[0]
                    from urllib.parse import unquote
                    blob_name = unquote(blob_name)
                    
                    blob = self.bucket.blob(blob_name)
                    import asyncio
                    content = await asyncio.to_thread(blob.download_as_bytes)
                    return content
            except Exception as e:
                print(f"Failed to download bytes from GCS bucket: {e}")
        return None

storage_service = StorageService()
