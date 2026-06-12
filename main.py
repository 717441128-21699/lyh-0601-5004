import uvicorn
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))

from backend.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "backend:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info",
    )
