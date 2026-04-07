from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _is_local_base_url(base_url: str) -> bool:
    hostname = (urlparse(base_url).hostname or "").strip().lower()
    return hostname in {"localhost", "127.0.0.1", "::1"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FOOTORACLE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        str_strip_whitespace=True,
    )

    env: Literal["development", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    model_provider: Literal["local-ollama", "local-openai-compatible", "mock"] = "local-ollama"
    model_name: str = Field(default="qwen3:8b", min_length=2, max_length=128)
    # Campo legacy: no se usa en providers locales, se mantiene por compatibilidad de contrato.
    model_api_key: SecretStr = SecretStr("local-not-used")
    model_version: str = Field(default="0.2.0", min_length=3, max_length=32)
    llm_primary_agents_enabled: bool = False
    llm_judge_agents_enabled: bool = False
    llm_temperature: float = Field(default=0.10, ge=0.0, le=1.0)
    llm_max_adjustment: float = Field(default=0.12, ge=0.0, le=0.35)
    llm_judge_max_adjustment: float = Field(default=0.10, ge=0.0, le=0.35)
    llm_request_timeout_seconds: float = Field(default=9.0, gt=0.1, le=60.0)
    llm_local_only: bool = True
    ollama_base_url: str = Field(default="http://127.0.0.1:11434", min_length=10, max_length=200)
    local_openai_compat_base_url: str = Field(
        default="http://127.0.0.1:1234/v1",
        min_length=10,
        max_length=200,
    )
    local_openai_compat_api_key: SecretStr = SecretStr("local")

    data_provider: Literal["mock", "api-football", "football-data", "real-auto"] = "mock"
    real_provider_priority: Literal["api-football", "football-data"] = "api-football"
    football_data_api_key: SecretStr = SecretStr("replace-me")
    api_football_base_url: str = Field(
        default="https://v3.football.api-sports.io",
        min_length=10,
        max_length=200,
    )
    football_data_org_api_key: SecretStr = SecretStr("replace-me")
    football_data_org_base_url: str = Field(
        default="https://api.football-data.org",
        min_length=10,
        max_length=200,
    )

    cache_ttl_seconds: int = Field(default=120, ge=1, le=3600)
    cache_max_size: int = Field(default=1024, ge=16, le=200_000)
    evaluation_batch_max_size: int = Field(default=64, ge=1, le=512)
    evaluation_batch_concurrency: int = Field(default=6, ge=1, le=64)
    audit_log_enabled: bool = True
    audit_log_path: str | None = Field(default="artifacts/prediction_audit.jsonl", max_length=260)
    prediction_history_enabled: bool = True
    prediction_history_db_path: str | None = Field(
        default="artifacts/prediction_history.sqlite3",
        max_length=260,
    )
    prediction_history_export_dir: str = Field(default="artifacts/exports", max_length=260)
    request_timeout_seconds: float = Field(default=12.0, gt=0.1, le=120.0)
    data_soft_timeout_seconds: float = Field(default=5.0, gt=0.1, le=60.0)

    bookmaker_blend_weight_max: float = Field(default=0.25, ge=0.0, le=0.60)
    form_momentum_enabled: bool = True
    form_momentum_max_shift: float = Field(default=0.06, ge=0.0, le=0.20)
    risk_low_confidence_threshold: float = Field(default=0.57, ge=0.0, le=1.0)
    risk_entropy_threshold: float = Field(default=0.92, ge=0.0, le=1.0)

    lightning_store_uri: str | None = None
    lightning_runner_mode: Literal["shared-memory", "client-server"] = "shared-memory"

    @model_validator(mode="after")
    def validate_local_llm_configuration(self) -> Settings:
        if (
            self.model_provider == "mock"
            and (self.llm_primary_agents_enabled or self.llm_judge_agents_enabled)
        ):
            raise ValueError(
                "Con llm_primary_agents_enabled=true o llm_judge_agents_enabled=true, "
                "model_provider debe ser "
                "'local-ollama' o 'local-openai-compatible'."
            )

        if (
            self.llm_local_only
            and self.model_provider == "local-ollama"
            and not _is_local_base_url(self.ollama_base_url)
        ):
            raise ValueError(
                "ollama_base_url debe apuntar a localhost/127.0.0.1/::1 "
                "cuando llm_local_only=true."
            )

        if (
            self.llm_local_only
            and self.model_provider == "local-openai-compatible"
            and not _is_local_base_url(self.local_openai_compat_base_url)
        ):
            raise ValueError(
                "local_openai_compat_base_url debe apuntar a localhost/127.0.0.1/::1 "
                "cuando llm_local_only=true."
            )

        return self

    @model_validator(mode="after")
    def validate_production_real_data_only(self) -> Settings:
        if self.env != "production":
            return self

        if self.data_provider == "mock":
            raise ValueError("En producción, data_provider no puede ser 'mock'.")

        if self.data_provider == "api-football" and not self.has_api_football_key:
            raise ValueError(
                "En producción, FOOTORACLE_FOOTBALL_DATA_API_KEY debe estar configurada "
                "con un valor válido."
            )

        if self.data_provider == "football-data" and not self.has_football_data_org_key:
            raise ValueError(
                "En producción, FOOTORACLE_FOOTBALL_DATA_ORG_API_KEY debe estar "
                "configurada con un valor válido."
            )

        if (
            self.data_provider == "real-auto"
            and not self.has_api_football_key
            and not self.has_football_data_org_key
        ):
            raise ValueError(
                "En producción, con data_provider='real-auto' debes configurar al menos "
                "FOOTORACLE_FOOTBALL_DATA_API_KEY o FOOTORACLE_FOOTBALL_DATA_ORG_API_KEY."
            )

        return self

    @property
    def has_api_football_key(self) -> bool:
        api_key = self.football_data_api_key.get_secret_value().strip()
        return bool(api_key) and api_key != "replace-me"

    @property
    def has_football_data_org_key(self) -> bool:
        api_key = self.football_data_org_api_key.get_secret_value().strip()
        return bool(api_key) and api_key != "replace-me"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
