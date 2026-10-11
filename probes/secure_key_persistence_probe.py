"""獨立合成憑證探針；不讀寫正式服務憑證與資料。"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import keyring
from cryptography.fernet import Fernet, InvalidToken
from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.vault import Vault
from hybrid_gateway.vault_secret import get_secret
from platformdirs import user_data_path
from pydantic import SecretStr


def child(service, mode, root):
    backend = keyring.get_keyring()
    backend.persist = 2
    if mode == "write":
        for name in ("api-master", "history-master"):
            value = Fernet.generate_key().decode("ascii")
            backend.set_password(service, name, value)
            (root / (name + ".bin")).write_bytes(
                Fernet(value).encrypt(b"synthetic-only")
            )
        vault = Vault(
            root / "vault.db",
            backend.get_password(service, "api-master").encode("ascii"),
        )
        vault.put("openai", SecretStr("sk-" + "0" * 24))
        return {"written": True}
    vault = Vault(
        root / "vault.db", backend.get_password(service, "api-master").encode("ascii")
    )
    recovered = get_secret("openai", vault=vault).get_secret_value() == "sk-" + "0" * 24
    return {
        "api_ciphertext_survives_process_restart": recovered,
        **{
            name: Fernet(backend.get_password(service, name).encode("ascii")).decrypt(
                (root / (name + ".bin")).read_bytes()
            )
            == b"synthetic-only"
            for name in ("api-master", "history-master")
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--corrupt-cipher", action="store_true")
    parser.add_argument("--child", choices=["write", "read"])
    parser.add_argument("--service")
    parser.add_argument("--root", type=Path)
    args = parser.parse_args()
    if args.child:
        print(json.dumps(child(args.service, args.child, args.root)))
        return 0
    service = "hybrid_agent.probe.secure-key-persistence." + uuid4().hex
    backend = keyring.get_keyring()
    kind = type(backend).__module__ + "." + type(backend).__name__
    report = {"synthetic_only": True, "backend": kind, "checks": {}}
    try:
        if kind != "keyring.backends.Windows.WinVaultKeyring":
            raise RuntimeError("UNSUPPORTED_PROBE_BACKEND")
        with tempfile.TemporaryDirectory(prefix="secure-key-probe-") as directory:
            root = Path(directory)
            before = user_data_path("hybrid_agent", appauthor=False, roaming=False)
            commands = [
                sys.executable,
                "-B",
                str(Path(__file__).resolve()),
                "--service",
                service,
                "--root",
                str(root),
            ]
            subprocess.run(
                [*commands, "--child", "write"],
                check=True,
                capture_output=True,
                timeout=20,
            )
            if args.corrupt_cipher:
                (root / "api-master.bin").write_bytes(b"corrupt")
            check = json.loads(
                subprocess.run(
                    [*commands, "--child", "read"],
                    cwd=root,
                    check=True,
                    capture_output=True,
                    timeout=20,
                ).stdout
            )
            report["checks"].update(
                {
                    "two_master_domains_survive_process_restart": all(check.values()),
                    "api_ciphertext_survives_process_restart": check[
                        "api_ciphertext_survives_process_restart"
                    ],
                }
            )
            from keyring.backends.Windows import win32cred

            report["checks"]["machine_local_persistence"] = all(
                backend._resolve_credential(service, name)["Persist"]
                == win32cred.CRED_PERSIST_LOCAL_MACHINE
                for name in ("api-master", "history-master")
            )
            old = Path.cwd()
            try:
                os.chdir(root)
                report["checks"]["path_independent_of_worktree"] = (
                    before
                    == user_data_path("hybrid_agent", appauthor=False, roaming=False)
                )
            finally:
                os.chdir(old)
            with (
                closing(
                    sqlite3.connect((root / "vault.db").as_uri() + "?mode=ro", uri=True)
                ) as source,
                closing(sqlite3.connect(root / "candidate.db")) as target,
            ):
                source.backup(target)
                report["checks"]["sqlite_backup_integrity"] = (
                    target.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                )
            os.link(root / "candidate.db", root / "published.db")
            report["checks"]["atomic_publish_preserves_ciphertext"] = (
                root / "published.db"
            ).read_bytes() == (root / "candidate.db").read_bytes()
            try:
                os.link(root / "api-master.bin", root / "published.db")
                report["checks"]["existing_destination_not_overwritten"] = False
            except FileExistsError:
                report["checks"]["existing_destination_not_overwritten"] = (
                    root / "published.db"
                ).read_bytes() == (root / "candidate.db").read_bytes()
            report["checks"]["no_plaintext_in_probe_files"] = all(
                b"synthetic-only" not in p.read_bytes()
                and ("sk-" + "0" * 24).encode() not in p.read_bytes()
                for p in root.iterdir()
            )
            report["checks"]["wrong_master_rejected"] = False
            try:
                Fernet(Fernet.generate_key()).decrypt(
                    (root / "api-master.bin").read_bytes()
                )
            except InvalidToken:
                report["checks"]["wrong_master_rejected"] = True
        report["passed"] = all(report["checks"].values())
    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.SubprocessError,
        keyring.errors.KeyringError,
        VaultUnavailable,
    ) as error:
        report["passed"] = False
        report["failure_type"] = type(error).__name__
    finally:
        try:
            for name in ("api-master", "history-master"):
                if backend.get_password(service, name) is not None:
                    backend.delete_password(service, name)
            report["cleanup"] = (
                "passed"
                if all(
                    backend.get_password(service, name) is None
                    for name in ("api-master", "history-master")
                )
                else "failed"
            )
        except (OSError, ValueError, RuntimeError, keyring.errors.KeyringError):
            report["cleanup"] = "failed"
        report["passed"] = report.get("passed", False) and report["cleanup"] == "passed"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
