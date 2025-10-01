import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./cv_analyzer.db")

# Celery configuration
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "sqlite:///./celery_broker.db")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "sqlite:///./celery_results.db")

# File upload directory
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")

# Create upload directory if it doesn't exist
os.makedirs(UPLOAD_DIR, exist_ok=True)