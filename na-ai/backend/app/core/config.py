import os
from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NA AI — Indraprastha NEET Academy"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api"

    # Security
    JWT_SECRET_KEY: str = "change-this-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/na_ai_db"

    # Self-Hosted Local AI Configuration (Zero external API keys needed)
    # AI_PROVIDER: 'local' (built-in Python RAG + Pedagogical Synthesizer) or 'ollama' (local Ollama server)
    AI_PROVIDER: str = "local"
    EMBEDDING_BACKEND: str = "lightweight" if os.environ.get("RENDER") else "sentence_transformers"
    LOCAL_EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    EMBEDDING_DIMENSIONS: int = 384
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    LOCAL_TTS_RATE: int = 165

    # Storage
    STORAGE_BASE_DIR: str = "./storage"
    MAX_PDF_SIZE_MB: int = 100

    # OCR
    TESSERACT_CMD: str = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

    # Chunking & RAG
    CHUNK_SIZE_TOKENS: int = 450
    CHUNK_OVERLAP_TOKENS: int = 80
    RAG_TOP_K: int = 8
    RAG_MIN_SIMILARITY: float = 0.20

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_BASE_DIR).resolve()
        p.mkdir(parents=True, exist_ok=True)
        for sub in ("pdfs", "diagrams", "audio", "temp"):
            (p / sub).mkdir(parents=True, exist_ok=True)
        return p


@lru_cache()
def get_settings() -> Settings:
    return Settings()
