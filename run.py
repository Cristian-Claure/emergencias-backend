import uvicorn
from app.core.config import settings

if __name__ == "__main__":
    print(f"Starting local server at http://localhost:8000")
    print(f"Admin Panel available at http://localhost:8000/admin")
    
    # Run Uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
