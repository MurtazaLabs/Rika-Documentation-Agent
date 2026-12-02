"""Application configuration.

Values come from environment variables, falling back to the ``.env`` file at the
repository root. Environment variables always win over the file.
"""

from __future__ import annotations

import ipaddress
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> repository root
REPO_ROOT = Path(__file__).resolve().parents[2]

# Placeholder used in .env.example until the real embedding model is verified.
DIMENSION_PLACEHOLDER = "VERIFY_BEFORE_USE"


def _is_loopback_host(host: str) -> bool:
    """True for localhost, 127.0.0.0/8 and ::1."""
    value = host.strip().strip("[]").lower()
    if value in {"localhost", "::1"}:
        return True
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Rika"
    app_env: Literal["development", "test", "production"] = "development"
    app_debug: bool = True
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    # Infrastructure
    database_url: str = "postgresql+asyncpg://rika:change-me@127.0.0.1:5432/rika"
    redis_url: str = "redis://127.0.0.1:6379/0"

    # Local model servers (llama.cpp llama-server; any OpenAI-compatible server works)
    chat_base_url: str = "http://127.0.0.1:8080"
    chat_model_name: str = "local-chat-model"
    embedding_base_url: str = "http://127.0.0.1:8081"
    embedding_model_name: str = "local-embedding-model"
    # None until verified against the running embedding model. Ingestion refuses
    # to embed (and store) anything until it matches the vector column.
    embedding_dimension: int | None = None

    model_request_timeout: float = 30.0
    # Local chat generation is much slower than a metadata request, especially
    # with partial GPU offload, so it gets its own deadline.
    chat_timeout: float = 120.0
    # Embedding batches are much larger than a chat reply and run on the CPU,
    # so they get their own, more generous, deadline.
    embedding_timeout: float = 120.0
    readiness_timeout: float = 2.0
    # Simultaneous requests per model server. One slot matches the 4 GB GPU:
    # extra work waits in this process instead of queuing inside llama.cpp.
    chat_max_concurrency: int = 1
    embedding_max_concurrency: int = 1

    # --- Managed llama.cpp runtime -------------------------------------------
    # "external" keeps the original contract: start llama-server yourself.
    # "managed" makes Rika own the child processes and the model lifecycle.
    model_runtime: Literal["external", "managed"] = "external"
    model_backend: Literal["auto", "cuda", "vulkan", "cpu"] = "auto"
    model_autostart: bool = True
    model_start_timeout: float = 180.0
    # Explicit device id for llama.cpp (e.g. "Vulkan0" or "CUDA0"); empty lets
    # the runtime choose the device with the most free memory.
    model_gpu_device: str | None = None
    managed_chat_context: int = 4096
    managed_chat_gpu_layers: int = 99
    managed_embedding_gpu_layers: int = 0
    vendor_root: Path = REPO_ROOT / "vendor"
    models_root: Path = REPO_ROOT / "models"
    model_catalog_path: Path = (
        Path(__file__).resolve().parent / "model_runtime" / "catalog.json"
    )
    # Largest single model the downloader will accept. A guard against a bad
    # catalog entry filling the disk, not a recommendation.
    max_model_download_gb: float = 50.0

    # --- Network access -------------------------------------------------------
    # Empty means "loopback only, no login". Setting a token turns on the login
    # gate. A non-loopback APP_HOST without a token refuses to start.
    access_token: str = ""
    session_cookie_name: str = "rika_session"
    session_max_age_hours: int = 720
    secure_cookies: bool = False

    # Chat and RAG. Chunk and history budgets are characters rather than
    # tokens because the local model's tokenizer is not part of this service.
    chat_temperature: float = 0.2
    # Rika's shy voice from app/persona/*.md. Turning it off keeps the evidence
    # and citation contract but drops the character, for neutral evaluation.
    chat_persona: bool = True
    chat_max_tokens: int = 768
    chat_context_chunks: int = 8
    chat_context_max_chars: int = 6000
    chat_history_messages: int = 10
    chat_history_max_chars: int = 2000
    chat_retrieval_history_turns: int = 2
    # Whole-prompt ceiling. A 4K-context model needs room for the reply, so the
    # default leaves roughly 3K tokens for the prompt at ~4 characters/token.
    chat_prompt_max_chars: int = 12000
    chat_question_max_chars: int = 3000

    # Retrieval fusion. The floor stays at 0 (off) until a measured run picks a
    # value: a single-signal hit scores ~1/61, so a floor chosen by intuition
    # would silently discard usable evidence.
    retrieval_min_score: float = 0.0
    retrieval_vector_weight: float = 1.0
    retrieval_keyword_weight: float = 1.0
    # "rank" orders by best single-signal rank, "rrf" by fused score alone.
    # "rank" measured better on both curated corpora (plan section 4.5).
    retrieval_fusion: Literal["rank", "rrf"] = "rank"
    # Deterministic: chunks whose symbol the query names are ordered first.
    retrieval_symbol_boost: bool = True
    # Deterministic evidence reranking over the candidate pool: symbol,
    # filename, heading and term coverage. Measured: recall@10 0.607 -> 0.714
    # on Rika and precision 0.230 -> 0.380 on Mai with nothing lost at
    # recall@5 (plan section 4.10).
    retrieval_rerank: bool = True

    # Coverage pass (G3): a bounded follow-up retrieval for the parts of a
    # compound question the first pass left uncovered. Off by default until a
    # measured run justifies turning it on for chat.
    chat_coverage_enabled: bool = False
    chat_coverage_max_rounds: int = 2
    chat_coverage_max_followups: int = 2
    # Room for the initial pass plus up to three chunks per follow-up round;
    # a tighter budget put every follow-up hit past the cut.
    chat_coverage_max_chunks: int = 14
    chat_coverage_max_documents: int = 6
    chat_coverage_deadline_ms: float = 2000.0

    # Storage
    storage_root: Path = REPO_ROOT / "storage"
    max_upload_mb: int = 100
    max_archive_files: int = 5000
    max_archive_expanded_mb: int = 1000

    # Chunking (characters, not tokens: this is a local retrieval index, not a
    # model-specific tokenizer). Chunks are cut on line boundaries.
    chunk_size_chars: int = 1200
    chunk_overlap_chars: int = 200
    # Chunks sent to /v1/embeddings per request.
    embedding_batch_size: int = 16

    # Frontend dev origins allowed to call the API
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    log_level: str = "INFO"

    @field_validator("embedding_dimension", mode="before")
    @classmethod
    def _parse_dimension(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned or cleaned.upper() == DIMENSION_PLACEHOLDER:
                return None
        return value

    @field_validator("storage_root", mode="before")
    @classmethod
    def _resolve_storage_root(cls, value: object) -> object:
        if value is None or value == "":
            return REPO_ROOT / "storage"
        path = Path(str(value)).expanduser()
        return path if path.is_absolute() else (REPO_ROOT / path).resolve()

    @field_validator("vendor_root", "models_root", "model_catalog_path", mode="before")
    @classmethod
    def _resolve_optional_path(cls, value: object) -> object:
        if value is None or value == "":
            return value
        path = Path(str(value)).expanduser()
        return path if path.is_absolute() else (REPO_ROOT / path).resolve()

    @field_validator("max_model_download_gb", "model_start_timeout")
    @classmethod
    def _check_positive_model_limit(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("model download and startup limits must be positive")
        return value

    @field_validator("access_token")
    @classmethod
    def _check_access_token(cls, value: str) -> str:
        token = value.strip()
        if token and len(token) < 12:
            raise ValueError(
                "RIKA_ACCESS_TOKEN must be at least 12 characters when enabled"
            )
        return token

    @field_validator("embedding_batch_size")
    @classmethod
    def _check_batch_size(cls, value: int) -> int:
        if value < 1:
            raise ValueError("EMBEDDING_BATCH_SIZE must be at least 1")
        return value

    @field_validator("chat_temperature")
    @classmethod
    def _check_temperature(cls, value: float) -> float:
        if not 0.0 <= value <= 2.0:
            raise ValueError("CHAT_TEMPERATURE must be between 0 and 2")
        return value

    @field_validator("retrieval_min_score")
    @classmethod
    def _check_min_score(cls, value: float) -> float:
        if value < 0:
            raise ValueError("RETRIEVAL_MIN_SCORE must not be negative")
        return value

    @field_validator("chat_coverage_max_rounds")
    @classmethod
    def _check_coverage_rounds(cls, value: int) -> int:
        if not 1 <= value <= 3:
            raise ValueError("CHAT_COVERAGE_MAX_ROUNDS must be between 1 and 3")
        return value

    @field_validator("chat_coverage_max_followups")
    @classmethod
    def _check_coverage_followups(cls, value: int) -> int:
        if not 1 <= value <= 4:
            raise ValueError("CHAT_COVERAGE_MAX_FOLLOWUPS must be between 1 and 4")
        return value

    @field_validator("chat_coverage_max_chunks", "chat_coverage_max_documents")
    @classmethod
    def _check_coverage_budget(cls, value: int) -> int:
        if value < 1:
            raise ValueError("coverage chunk and document budgets must be positive")
        return value

    @field_validator("chat_coverage_deadline_ms")
    @classmethod
    def _check_coverage_deadline(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("CHAT_COVERAGE_DEADLINE_MS must be positive")
        return value

    @field_validator("retrieval_vector_weight", "retrieval_keyword_weight")
    @classmethod
    def _check_signal_weight(cls, value: float) -> float:
        if value < 0:
            raise ValueError("retrieval signal weights must not be negative")
        return value

    @field_validator("chat_max_tokens", "chat_context_chunks")
    @classmethod
    def _check_positive_chat_limit(cls, value: int) -> int:
        if value < 1:
            raise ValueError("chat token and context limits must be at least 1")
        return value

    @field_validator(
        "chat_context_max_chars",
        "chat_history_max_chars",
        "chat_timeout",
        "chat_prompt_max_chars",
        "chat_question_max_chars",
    )
    @classmethod
    def _check_positive_chat_budget(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("chat time and character budgets must be positive")
        return value

    @field_validator("chat_history_messages", "chat_retrieval_history_turns")
    @classmethod
    def _check_non_negative_chat_history(cls, value: int) -> int:
        if value < 0:
            raise ValueError("chat history limits must not be negative")
        return value

    @field_validator("log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        level = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if level not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return level

    @model_validator(mode="after")
    def _require_auth_for_remote_access(self) -> "Settings":
        """Fail closed before a non-loopback bind can expose project material."""
        if self.access_token or _is_loopback_host(self.app_host):
            return self
        raise ValueError(
            "APP_HOST exposes Rika beyond loopback but RIKA_ACCESS_TOKEN is "
            "empty. Set a token before allowing network access."
        )

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def auth_enabled(self) -> bool:
        return bool(self.access_token)

    @property
    def upload_limit_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def archive_expanded_limit_bytes(self) -> int:
        return self.max_archive_expanded_mb * 1024 * 1024

    @property
    def uploads_root(self) -> Path:
        return self.storage_root / "uploads"

    @property
    def temp_root(self) -> Path:
        return self.storage_root / "temp"

    @property
    def model_logs_root(self) -> Path:
        return self.storage_root / "logs"

    @property
    def model_state_path(self) -> Path:
        return self.storage_root / "model-runtime.json"

    @property
    def downloads_root(self) -> Path:
        return self.models_root / ".downloads"

    @property
    def chat_model_dir(self) -> Path:
        return self.models_root / "llm"

    @property
    def embedding_model_dir(self) -> Path:
        return self.models_root / "embeddings"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
