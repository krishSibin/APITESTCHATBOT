import os
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
API_ROOT_FOLDER = os.getenv("API_ROOT_FOLDER", "./apis/")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./agent.db")
REPORT_OUTPUT_DIR = os.getenv("REPORT_OUTPUT_DIR", "./reports/")
