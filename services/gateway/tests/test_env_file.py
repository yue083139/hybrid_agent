"""倉庫根目錄 .env 不論從哪個工作目錄啟動都要讀到（env-file-root）。"""

from pathlib import Path

from hybrid_gateway import config


def test_repo_root_points_at_repository():
    root = config.REPO_ROOT
    assert (root / ".env.example").is_file()
    assert (root / "Makefile").is_file()
    assert config.ENV_FILES[0] == root / ".env"


def test_root_env_read_from_other_cwd(tmp_path, monkeypatch):
    root_env = tmp_path / "root.env"
    root_env.write_text(
        "HYBRID_GATEWAY_PORT=8123\nHYBRID_OLLAMA_CLASSIFIER_MODEL=qwen3:1.7b\n", encoding="utf-8"
    )
    elsewhere = tmp_path / "services" / "gateway"
    elsewhere.mkdir(parents=True)
    monkeypatch.chdir(elsewhere)
    settings = config.Settings(_env_file=(root_env, ".env"))
    assert settings.gateway_port == 8123
    # 寫在 .env 的模型視為明示：make dev 照用、不以裝置推薦覆蓋（README「明示時照用」）。
    assert "ollama_classifier_model" in settings.model_fields_set


def test_cwd_env_overrides_root_and_environment_overrides_both(tmp_path, monkeypatch):
    root_env = tmp_path / "root.env"
    root_env.write_text("HYBRID_GATEWAY_PORT=8123\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    Path(".env").write_text("HYBRID_GATEWAY_PORT=8124\n", encoding="utf-8")
    assert config.Settings(_env_file=(root_env, ".env")).gateway_port == 8124
    monkeypatch.setenv("HYBRID_GATEWAY_PORT", "8125")
    assert config.Settings(_env_file=(root_env, ".env")).gateway_port == 8125


def test_example_does_not_pin_classifier_model():
    text = (config.REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    active = [line for line in text.splitlines() if line.startswith("HYBRID_OLLAMA_CLASSIFIER_MODEL=")]
    assert active == [], "複製 .env.example 不得把分類模型變成明示而關掉裝置推薦"
