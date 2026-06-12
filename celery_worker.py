# Celery Worker Entrypoint
# To run locally: celery -A celery_worker.celery_app worker --loglevel=info

from app.tasks.pipeline_ia import celery_app

# Explicitly export tasks to make sure they are registered
import app.tasks.pipeline_ia

if __name__ == "__main__":
    print("Starting Celery Worker directly...")
    celery_app.start()
