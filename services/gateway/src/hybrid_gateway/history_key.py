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
