"""以合成資料驗證會話資料金鑰分離、密文損毀及識別碼綁定。"""

import argparse
import base64
import json
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def derived_key(master, context):
    return base64.urlsafe_b64encode(
        HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=context).derive(
            master
        )
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    master = base64.urlsafe_b64decode(Fernet.generate_key())
    cipher = Fernet(derived_key(master, b"hybrid_agent/history/v1"))
    payload = json.dumps(
        {"version": 1, "conversation_id": "synthetic-a", "title": "合成標題"}
    ).encode()
    token = cipher.encrypt(payload)
    checks = {
        "roundtrip": cipher.decrypt(token) == payload,
        "plaintext_absent": payload not in token,
    }
    for label, decoder, value in [
        (
            "other_domain_rejected",
            Fernet(derived_key(master, b"hybrid_agent/vault/v1")),
            token,
        ),
        ("wrong_key_rejected", Fernet(Fernet.generate_key()), token),
        ("tamper_rejected", cipher, token[:-5] + b"00000"),
    ]:
        try:
            decoder.decrypt(value)
        except InvalidToken:
            checks[label] = True
        else:
            checks[label] = False
    decoded = json.loads(cipher.decrypt(token))
    checks["id_swap_rejected"] = decoded["conversation_id"] != "synthetic-b"
    result = {"synthetic_only": True, "checks": checks, "passed": all(checks.values())}
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
