"""Application settings, validated once at startup."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

ROOT = Path(__file__).resolve().parent.parent
ALL_COLLECTIONS = ("bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah")
CsvList = Annotated[list[str], NoDecode]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    nvidia_api_key: SecretStr = SecretStr("")
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_rerank_base_url: str = "https://ai.api.nvidia.com/v1/retrieval"
    llm_model: str = "auto"
    llm_candidates: CsvList = ["nvidia/nemotron-3-ultra-550b-a55b", "moonshotai/kimi-k3.1-pro"]
    llm_reserve_model: str = "z-ai/glm-5.3-flash"
    # Two tasks have a model of their own, and the main model does them only if that one is down.
    # This also saves calls: NVIDIA takes only so many a minute for each model.
    # Grading needs English only, so a small, fast model does it as well (eval/models.md).
    llm_grading_model: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    # Comparing an answer with its hadiths needs good Urdu and a moment of thought. In order of trust: the
    # first found every wrong word of the test set, the second 60 of 63, the main model 59 (eval/checker.md).
    llm_checking_model: CsvList = ["thinkingmachines/inkling-2-mini", "qwen/qwen4-35b-a3b"]
    # Let the model reason before grading, writing and verifying. Answers then take about three
    # minutes instead of half a minute (measured with nemotron-3.5-super on 2026-12-26).
    llm_thinking: bool = False
    # "local" runs EMBEDDING_MODEL on this computer from data/models (scripts/download_model.py).
    embedding_provider: Literal["nvidia", "local"] = "nvidia"
    embedding_model: str = "nvidia/nemotron-3.5-embed-8b"
    embedding_dimensions: int = Field(1024, ge=32, le=4096)
    embedding_batch_size: int = Field(32, ge=1, le=128)
    embedding_threads: int = Field(2, ge=1)
    nvidia_requests_per_minute: int = Field(35, ge=1)
    # A folder means Qdrant local file mode. Leave it empty to use the server at qdrant_url.
    qdrant_path: str = "data/qdrant"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr = SecretStr("")
    # "local" runs RERANKER_MODEL on this computer from data/models (scripts/download_model.py).
    reranker: Literal["nvidia", "local", "none"] = "nvidia"
    reranker_model: str = "nvidia/nemotron-3.5-rerank-8b"
    enabled_collections: CsvList = ["bukhari", "muslim"]

    jwt_secret: SecretStr = SecretStr("")
    access_token_minutes: int = Field(15, ge=1)
    refresh_token_days: int = Field(14, ge=1)
    cors_origins: CsvList = ["http://localhost:5173"]
    app_env: Literal["development", "production"] = "development"
    allowed_hosts: CsvList = ["localhost", "127.0.0.1"]
    login_attempts_per_minute: int = Field(10, ge=1)
    chat_messages_per_minute: int = Field(10, ge=1)

    max_rewrites: int = Field(2, ge=0, le=5)
    max_regenerations: int = Field(1, ge=0, le=3)
    max_evidence: int = Field(6, ge=1)
    evidence_word_budget: int = Field(9000, ge=100)
    candidates_per_list: int = Field(50, ge=1)
    rrf_k: int = Field(30, ge=1)
    rerank_candidates: int = Field(60, ge=1, le=512)
    retrieval_top_k: int = Field(10, ge=1)
    # Hadiths that only the searches for the topic and its other sides found, added to the ones above.
    retrieval_more: int = Field(38, ge=0)
    # Graded in one request. Some short requests at once are faster than one long one.
    grading_batch: int = Field(12, ge=1)
    near_duplicate_threshold: float = Field(0.2, gt=0, le=1)
    # The same saying through other narrators shares few Arabic words, but its translation means the same.
    # Measured with multilingual-e5-small, whose scores are all high; another embedding model needs its own.
    same_meaning_threshold: float = Field(0.95, gt=0, le=1)

    # Not named DATA_DIR: that variable is commonly set by unrelated programs.
    hadith_data_dir: Path = ROOT / "data"
    model_selection_path: Path = ROOT / "config" / "model_selection.json"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Let the project's .env win over machine-wide variables of the same name."""
        return init_settings, dotenv_settings, env_settings, file_secret_settings

    @field_validator(
        "llm_candidates", "llm_checking_model", "enabled_collections", "cors_origins", "allowed_hosts", mode="before"
    )
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("enabled_collections")
    @classmethod
    def _known_collections(cls, value: list[str]) -> list[str]:
        unknown = set(value) - set(ALL_COLLECTIONS)
        if unknown or not value:
            raise ValueError(f"ENABLED_COLLECTIONS is empty or has unknown names: {sorted(unknown)}")
        return value

    @model_validator(mode="after")
    def _no_wildcards(self) -> "Settings":
        if any("*" in origin for origin in self.cors_origins):
            raise ValueError("CORS_ORIGINS must list exact origins, never *")
        if any("*" in host for host in self.allowed_hosts):
            raise ValueError("ALLOWED_HOSTS must list exact hosts, never *")
        return self

    def require_server_secrets(self) -> None:
        """Called by the web app; scripts such as ingestion do not need a JWT secret."""
        if len(self.jwt_secret.get_secret_value()) < 32:
            raise RuntimeError("JWT_SECRET must be set to at least 32 characters")

    @property
    def qdrant_folder(self) -> Path | None:
        return ROOT / self.qdrant_path if self.qdrant_path else None

    @property
    def embedding_folder(self) -> Path:
        return self.hadith_data_dir / "models" / self.embedding_model.rsplit("/", 1)[-1]

    @property
    def reranker_folder(self) -> Path:
        return self.hadith_data_dir / "models" / self.reranker_model.rsplit("/", 1)[-1]

    @property
    def hadith_db(self) -> Path:
        return self.hadith_data_dir / "hadith.sqlite"

    @property
    def app_db(self) -> Path:
        return self.hadith_data_dir / "app.sqlite"

    @property
    def checkpoint_db(self) -> Path:
        return self.hadith_data_dir / "checkpoints.sqlite"


@lru_cache
def get_settings() -> Settings:
    return Settings()
