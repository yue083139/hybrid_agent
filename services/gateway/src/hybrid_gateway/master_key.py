"""主密鑰只來自環境或受信任 OS 後端；取得失敗不得重建。"""

import keyring
from cryptography.fernet import Fernet
from pydantic import SecretStr


class VaultUnavailable(Exception):
    def __init__(self):
        super().__init__("VAULT_UNAVAILABLE")


TRUSTED_BACKENDS = {
    ("keyring.backends.Windows", "WinVaultKeyring"),
    ("keyring.backends.macOS", "Keyring"),
    ("keyring.backends.SecretService", "Keyring"),
}


def acquire_master_key(secret: SecretStr | None, *, get_backend=None) -> bytes:
    try:
        if secret is not None:
            value = secret.get_secret_value().encode("ascii")
        else:
            backend = (get_backend or keyring.get_keyring)()
            kind = type(backend)
            if (kind.__module__, kind.__name__) not in TRUSTED_BACKENDS:
                raise VaultUnavailable()
            stored = backend.get_password("hybrid_agent", "master-key")
            if stored is None:
                value = Fernet.generate_key()
                backend.set_password("hybrid_agent", "master-key", value.decode("ascii"))
            else:
                value = stored.encode("ascii")
        Fernet(value)
        return value
    except Exception:
        raise VaultUnavailable() from None
