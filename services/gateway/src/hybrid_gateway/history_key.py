"""會話獨立主密鑰只讀取；初始化是空儲存上的顯式操作。"""

import keyring
from cryptography.fernet import Fernet

from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.master_key import TRUSTED_BACKENDS


def trusted_backend():
    backend = keyring.get_keyring()
    kind = type(backend)
    if (kind.__module__, kind.__name__) not in TRUSTED_BACKENDS:
        raise HistoryError("HISTORY_KEY_UNAVAILABLE")
    return backend


def acquire_history_key(secret=None):
    try:
        value = (
            secret.get_secret_value()
            if secret is not None
            else trusted_backend().get_password("hybrid_agent", "history-master-key")
        )
        if value is None:
            raise ValueError()
        key = value.encode("ascii")
        Fernet(key)
        return key
    except Exception:
        raise HistoryError("HISTORY_KEY_UNAVAILABLE") from None


async def initialize_history_key(backend, secret=None):
    try:
        if await backend.keys():
            raise HistoryError("HISTORY_KEY_UNAVAILABLE")
        if secret is not None:
            return acquire_history_key(secret)
        vault = trusted_backend()
        existing = vault.get_password("hybrid_agent", "history-master-key")
        if existing is not None:
            return acquire_history_key()
        key = Fernet.generate_key()
        vault.set_password("hybrid_agent", "history-master-key", key.decode("ascii"))
        return acquire_history_key()
    except HistoryError:
        raise
    except Exception:
        raise HistoryError("HISTORY_KEY_UNAVAILABLE") from None
