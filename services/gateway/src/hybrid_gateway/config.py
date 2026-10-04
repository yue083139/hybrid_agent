from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HYBRID_", env_file=".env", extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    # 分類模型選型屬 S 檔（CLAUDE.md 分檔表），改預設值要走卡
    ollama_classifier_model: str = "qwen3:14b"
    high_risk_action: str = "LOCAL"
    gateway_port: int = 8000
    allowed_origins: str = ""
    master_key: SecretStr | None = None
    vault_path: Path = Path(__file__).resolve().parents[4] / "data" / "vault.db"

    @field_validator("high_risk_action")
    @classmethod
    def valid_action(cls, value: str) -> str:
        if value not in {"LOCAL", "BLOCK"}:
            raise ValueError("高危處置只能為 LOCAL 或 BLOCK")
        return value

    @property
    def origins(self) -> set[str]:
        return {f"http://127.0.0.1:{self.gateway_port}", f"http://localhost:{self.gateway_port}"} | {
            value.strip() for value in self.allowed_origins.split(",") if value.strip()
        }


def get_settings() -> Settings:
    return Settings()
