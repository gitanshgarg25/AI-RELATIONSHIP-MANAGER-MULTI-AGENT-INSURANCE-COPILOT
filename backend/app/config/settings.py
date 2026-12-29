"""Environment-based application configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Central configuration loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "AI Relationship Manager – Multi-Agent Insurance Copilot"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Demonstration access control
    app_api_key: str = ""
    demo_default_role: str = "rm"

    # Database (SQLite default; PostgreSQL compatible via DATABASE_URL)
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'db' / 'insurance_copilot.db').as_posix()}"

    # LLM configuration
    llm_provider: Literal["demo", "openai", "gemini", "anthropic"] = "demo"
    llm_model: str = ""
    llm_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    llm_timeout_seconds: int = Field(default=30, ge=5, le=180)
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    # Optional provider keys (never logged or returned in API responses)
    openai_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""

    # RAG & Vector Store
    vector_store_backend: Literal["chroma", "local_json"] = "chroma"
    chroma_persist_dir: str = str(PROJECT_ROOT / "data" / "chroma")
    chroma_collection_name: str = "insurance_policies"
    embedding_provider: Literal["local_hybrid", "sentence_transformers", "openai"] = "local_hybrid"
    sentence_transformer_model: str = "all-MiniLM-L6-v2"
    rag_chunk_size: int = Field(default=700, ge=200, le=2000)
    rag_chunk_overlap: int = Field(default=120, ge=0, le=500)
    rag_top_k: int = Field(default=4, ge=1, le=12)

    # File Upload Security
    upload_dir: str = str(PROJECT_ROOT / "data" / "uploads")
    sample_policies_dir: str = str(PROJECT_ROOT / "data" / "sample_policies")
    eval_reports_dir: str = str(PROJECT_ROOT / "data" / "eval_reports")
    max_upload_size_mb: int = Field(default=10, ge=1, le=50)
    allowed_upload_extensions: List[str] = [".pdf", ".txt"]

    # Networking
    cors_origins: str = "http://localhost:8501,http://127.0.0.1:8501"
    seed_demo_data: bool = True

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_llm_provider(self) -> str:
        """Returns 'demo' when no valid API key is present for the selected provider."""
        if self.llm_provider == "openai" and self.openai_api_key.strip():
            return "openai"
        if self.llm_provider == "gemini" and self.gemini_api_key.strip():
            return "gemini"
        if self.llm_provider == "anthropic" and self.anthropic_api_key.strip():
            return "anthropic"
        return "demo"

    @property
    def is_demo_mode(self) -> bool:
        return self.effective_llm_provider == "demo"

    def ensure_directories(self) -> None:
        """Create required local runtime directories safely."""
        for path_str in [
            self.chroma_persist_dir,
            self.upload_dir,
            self.sample_policies_dir,
            self.eval_reports_dir,
        ]:
            Path(path_str).mkdir(parents=True, exist_ok=True)
        if self.database_url.startswith("sqlite:///"):
            db_path = self.database_url.replace("sqlite:///", "", 1)
            if db_path and db_path != ":memory:":
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
