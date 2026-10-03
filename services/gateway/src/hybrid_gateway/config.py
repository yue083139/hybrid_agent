from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HYBRID_", env_file=".env", extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    # 分類模型選型屬 S 檔（CLAUDE.md 分檔表），改預設值要走卡
    ollama_classifier_model: str = "qwen3:14b"


def get_settings() -> Settings:
    return Settings()
