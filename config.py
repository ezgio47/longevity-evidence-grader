import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
NCBI_API_KEY = os.getenv("NCBI_API_KEY", "")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "medgemma:latest")
OLLAMA_REPORT_MODEL = os.getenv("OLLAMA_REPORT_MODEL", "gemma3:4b")
USE_OLLAMA = os.getenv("USE_OLLAMA", "false").lower() == "true"

PUBMED_MAX_RESULTS = int(os.getenv("PUBMED_MAX_RESULTS", "20"))
CLINICALTRIALS_MAX_RESULTS = int(os.getenv("CLINICALTRIALS_MAX_RESULTS", "10"))
WEB_SEARCH_MAX_RESULTS = int(os.getenv("WEB_SEARCH_MAX_RESULTS", "10"))
SOCIAL_MEDIA_MAX_PER_SUB = int(os.getenv("SOCIAL_MEDIA_MAX_PER_SUB", "5"))
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "output")

GEMINI_MODEL = "gemini-1.5-flash"
