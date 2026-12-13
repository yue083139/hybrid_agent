"""answer-language 真棧：真 gateway（進程內）＋真本機 Ollama；只記統計，不存回答原文。

用法（repo 根目錄）：uv run --project services/gateway python probes/answer_language_live.py
資料目錄、主密鑰與 ACL 比照單元測試夾具隔離，不碰開發機的真實設定與金鑰庫。
"""

import sys
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "services" / "gateway" / "tests")]

from history_helpers import MemoryBackend
from hybrid_gateway import master_key, storage_lock, storage_paths
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.vault import Vault

from ops.gate_zh_hant import SIMPLIFIED_ONLY

ORIGIN = {"Origin": "http://127.0.0.1:8000"}
TRADITIONAL_MARKS = set(
    "這們說時為國門發實現設計驗證對話務開關問題個來還經過讓應該統規則級錄權險數輸處檔審評環測試線層斷從與將"
)
QUESTION = "請用三句話說明什麼是雜湊表。"
TARGET = {"provider": "ollama", "model": "qwen3:4b"}


def stats(text: str) -> str:
    cjk = sum(1 for c in text if "一" <= c <= "鿿")
    simplified = sum(c in SIMPLIFIED_ONLY for c in text)
    traditional = sum(c in TRADITIONAL_MARKS for c in text)
    ratio = cjk / max(len(text), 1)
    return f"字數={len(text)} CJK占比={ratio:.0%} 簡體特徵字={simplified} 繁體特徵字={traditional}"


def main() -> None:
    root = Path(tempfile.mkdtemp())
    profile = root / "profile"
    storage_paths.access_acl = lambda *args, **kwargs: None
    storage_paths.profile_root = lambda: profile
    storage_lock.profile_root = lambda: profile
    master_key.keyring.get_keyring = lambda: None
    app = create_app(
        web_dist=None,
        vault=Vault(root / "vault.db", Fernet.generate_key()),
        history=ConversationStore(MemoryBackend(), Fernet.generate_key()),
        settings=Settings(_env_file=None, data_dir=root / "data"),
    )
    with TestClient(
        app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)
    ) as client:
        for language in ("NONE", "ZH_HANT", "ZH_HANS", "EN"):
            saved = client.put(
                "/v1/answer-language", json={"language": language}, headers=ORIGIN
            )
            assert saved.status_code == 200, saved.status_code
            body = {"message": QUESTION, "target": TARGET}
            result = client.post("/v1/chat", json=body, headers=ORIGIN).json()
            print(
                f"{language}: route={result['route']} {stats(result.get('answer') or '')}"
            )


if __name__ == "__main__":
    main()
