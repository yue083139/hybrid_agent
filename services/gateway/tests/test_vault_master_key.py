import base64
from unittest.mock import Mock

import pytest
from pydantic import SecretStr

from hybrid_gateway.master_key import VaultUnavailable, acquire_master_key

MASTER = base64.urlsafe_b64encode(b"0" * 32).decode()


def backend(module="keyring.backends.Windows", name="WinVaultKeyring"):
    return type(
        name, (), {"__module__": module, "get_password": Mock(return_value=MASTER), "set_password": Mock()}
    )()


def test_environment_first_no_os_access():
    get_backend = Mock(side_effect=AssertionError("不應讀 OS"))
    assert acquire_master_key(SecretStr(MASTER), get_backend=get_backend) == MASTER.encode()
    get_backend.assert_not_called()


@pytest.mark.parametrize(
    ("module", "name"),
    [
        ("keyrings.alt.file", "PlaintextKeyring"),
        ("keyring.backends.fail", "Keyring"),
        ("keyring.backends.chainer", "ChainerBackend"),
    ],
)
def test_untrusted_backend_rejected(module, name):
    b = backend(module, name)
    with pytest.raises(VaultUnavailable):
        acquire_master_key(None, get_backend=lambda: b)
    b.get_password.assert_not_called()
    b.set_password.assert_not_called()


def test_read_failure_never_rebuilds():
    b = backend()
    b.get_password.side_effect = RuntimeError("sk-" + "0" * 24)
    with pytest.raises(VaultUnavailable) as error:
        acquire_master_key(None, get_backend=lambda: b)
    assert "sk-" not in str(error.value)
    b.set_password.assert_not_called()


def test_first_creation_only_when_absent_and_persisted():
    b = backend()
    b.get_password.return_value = None
    result = acquire_master_key(None, get_backend=lambda: b)
    b.set_password.assert_called_once_with("hybrid_agent", "master-key", result.decode())


def test_invalid_existing_master_not_replaced():
    b = backend()
    b.get_password.return_value = "invalid"
    with pytest.raises(VaultUnavailable):
        acquire_master_key(None, get_backend=lambda: b)
    b.set_password.assert_not_called()
