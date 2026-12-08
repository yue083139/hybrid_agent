"""以加密金鑰庫執行單一雲端模型的 medium＋搜尋真棧探針。"""

import argparse
import asyncio
import json
from pathlib import Path

from hybrid_gateway.config import get_settings
from hybrid_gateway.egress import DispatchFailure, probe_capabilities
from hybrid_gateway.master_key import VaultUnavailable, acquire_master_key
from hybrid_gateway.provider_controls import ProviderControls
from hybrid_gateway.storage_paths import secure_directory
from hybrid_gateway.vault import Vault


def run(provider: str, model: str) -> dict:
    settings = get_settings()
    vault = Vault(settings.vault_path, acquire_master_key(settings.master_key))
    # 與 gateway 同一份控制檔：停用或搜尋關時 CLI 也不得送出（provider-controls D1、D5）。
    controls = ProviderControls()
    try:
        folder = secure_directory(settings.storage_paths.settings)
    except VaultUnavailable:
        folder = None
    controls.load(folder)
    try:
        return asyncio.run(probe_capabilities(provider, model, vault=vault, controls=controls))
    except DispatchFailure as error:
        return {"provider": provider, "model": model, "outcome": "failed", "code": error.code}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=("openai", "gemini", "anthropic"))
    parser.add_argument("model")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    result = run(args.provider, args.model)
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    args.output.write_text(output, encoding="utf-8")
    print(output, end="")
    passed = result.get("medium") == "passed" and result.get("search") == "passed"
    return 0 if passed and "failure" not in result and result.get("outcome") != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
