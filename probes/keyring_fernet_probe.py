"""探針：本機 OS 金鑰圈（keyring）能否存取主密鑰，Fernet 能否加解密並拒絕被竄改的密文。

用法：uv run --with keyring --with cryptography python probes/keyring_fernet_probe.py
探針寫入的金鑰圈項目在結束前刪除；示範用的 API 金鑰是全 0 假值。
"""
import keyring
from cryptography.fernet import Fernet, InvalidToken

SERVICE, USER = "hybrid_agent-probe", "master-key"

print("backend:", type(keyring.get_keyring()).__module__, type(keyring.get_keyring()).__name__)
master = Fernet.generate_key().decode()
keyring.set_password(SERVICE, USER, master)
back = keyring.get_password(SERVICE, USER)
print("roundtrip_equal:", back == master)

f = Fernet(back.encode())
token = f.encrypt(b"sk-" + b"0" * 24)
print("decrypt_ok:", f.decrypt(token) == b"sk-" + b"0" * 24)
tampered = token[:-2] + (b"AA" if token[-2:] != b"AA" else b"BB")
try:
    f.decrypt(tampered)
    print("tamper_rejected: False")
except InvalidToken:
    print("tamper_rejected: True")
try:
    Fernet(Fernet.generate_key()).decrypt(token)
    print("wrong_key_rejected: False")
except InvalidToken:
    print("wrong_key_rejected: True")

keyring.delete_password(SERVICE, USER)
print("cleanup_gone:", keyring.get_password(SERVICE, USER) is None)
