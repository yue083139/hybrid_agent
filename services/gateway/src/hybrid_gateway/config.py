from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from hybrid_gateway.storage_paths import data_paths, profile_root

# 倉庫根目錄的 .env（README「cp .env.example .env」）；make dev 從 services/gateway 啟動，只讀工作目錄會漏讀。
# 後列者優先：工作目錄的 .env 可覆寫根目錄；環境變數又優先於兩者（pydantic-settings 規則）。
REPO_ROOT = Path(__file__).resolve().parents[4]
ENV_FILES = (REPO_ROOT / ".env", ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HYBRID_", env_file=ENV_FILES, extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    # 分類模型選型屬 S 檔（CLAUDE.md 分檔表），改預設值要走卡
    ollama_classifier_model: str = "qwen3:4b"
    high_risk_action: str = "LOCAL"
    gateway_port: int = 8000
    allowed_origins: str = ""
    master_key: SecretStr | None = None
    history_master_key: SecretStr | None = None
    data_dir: Path = Field(default_factory=profile_root)
    history_backups_path: Path | None = None
    history_redis_port: int = Field(default=16379, ge=1024, le=65535)
    vault_path: Path | None = None

    @model_validator(mode="after")
    def default_storage_paths(self):
        if self.vault_path is None:
            self.vault_path = self.data_dir / "vault.db"
        if self.history_backups_path is None:
            self.history_backups_path = self.data_dir / "history-backups"
        return self

    @property
    def storage_paths(self):
        return data_paths(self.data_dir, self.vault_path, self.history_backups_path)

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
