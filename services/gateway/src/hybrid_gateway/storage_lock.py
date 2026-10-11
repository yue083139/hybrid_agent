"""OS 使用者層級的排他鎖；檔案保留，程序退出由 OS 釋鎖。"""

import os

from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_paths import checked_path, profile_root, secure_directory


class LifecycleLock:
    def __init__(self, root=None):
        self.root = checked_path(root if root is not None else profile_root())
        self.file = None

    def acquire(self):
        try:
            secure_directory(self.root)
            folder = secure_directory(self.root / "locks")
            path = checked_path(folder / "key-lifecycle.lock")
            descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
            self.file = os.fdopen(descriptor, "r+b", buffering=0)
            if os.name == "nt":
                import msvcrt

                if self.file.seek(0, os.SEEK_END) == 0:
                    self.file.write(b"0")
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return self
        except Exception:
            if self.file:
                self.file.close()
                self.file = None
            raise VaultUnavailable() from None

    def release(self):
        if self.file is not None:
            # close 會釋放 kernel lock；不能刪除鎖檔造成另一個 inode。
            self.file.close()
            self.file = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *args):
        self.release()
