"""顯卡預算比例的保存點（device-fit-classifier D6）。

非安全設定：只供下次 make dev 的模型推薦讀取（ops/device_fit.py 直接讀檔），判定、路由與出境不得讀它。
讀不出時以預設值生效並標 FALLBACK；日誌只記固定欄位，不記檔案內容、路徑與例外訊息。
"""

import json
import logging
import math
import os
import tempfile
import threading
from contextlib import suppress
from pathlib import Path

from hybrid_gateway.storage_paths import secure_file

FILE_NAME = "device-fit.json"
MAX_BYTES = 1024
DEFAULT = 0.4
log = logging.getLogger("hybrid_gateway.settings")


class SettingsUnavailable(Exception):
    pass


class InvalidRatio(Exception):
    pass


def checked_ratio(value) -> float:
    """0.1～0.9、0.05 的倍數；以整數步數比對，避開浮點 multipleOf 的誤差。"""
    # 非有限值與極大值先擋：round() 對 inf 拋 OverflowError，不屬驗證錯誤會變 500。
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 1:
        raise InvalidRatio()
    steps = round(value * 20)
    if abs(value * 20 - steps) > 1e-9 or not 2 <= steps <= 18:
        raise InvalidRatio()
    return steps / 20


def parse(raw: bytes) -> float:
    if len(raw) > MAX_BYTES:
        raise InvalidRatio()
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise InvalidRatio() from None
    if not isinstance(data, dict) or set(data) != {"version", "value"}:
        raise InvalidRatio()
    if type(data["version"]) is not int or data["version"] != 1:
        raise InvalidRatio()
    return checked_ratio(data["value"])


def write_atomic(path: Path, value: float) -> None:
    data = json.dumps({"version": 1, "value": value}).encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".device-fit.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        secure_file(Path(temporary), created=True)
        os.replace(temporary, path)
    except BaseException:
        with suppress(OSError):
            os.unlink(temporary)
        raise
    if os.name != "nt":
        folder = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)


class DeviceFitSetting:
    def __init__(self):
        self._lock = threading.Lock()
        self._folder: Path | None = None
        self._value, self.source = DEFAULT, "FALLBACK"

    def snapshot(self) -> tuple[float, str]:
        with self._lock:
            return self._value, self.source

    def load(self, folder: Path | None) -> None:
        """lifespan 於 secure_directory 成功後呼叫；folder 為 None 表示資料根不可用。"""
        with self._lock:
            self._folder = folder
            if folder is None:
                self._fallback("UNREADABLE")
                return
            path = folder / FILE_NAME
            try:
                with open(path, "rb") as file:
                    raw = file.read(MAX_BYTES + 1)
                secure_file(path)
                self._value, self.source = parse(raw), "RUNTIME"
            except FileNotFoundError:
                if folder.is_dir():
                    self._value, self.source = DEFAULT, "DEFAULT"
                else:
                    self._fallback("UNREADABLE")
            except InvalidRatio:
                self._fallback("INVALID")
            except Exception:
                self._fallback("UNREADABLE")

    def _fallback(self, reason: str) -> None:
        self._value, self.source = DEFAULT, "FALLBACK"
        log.warning("setting=device_fit fallback=DEFAULT reason=%s", reason)

    def update(self, value: float, *, available: bool) -> tuple[float, str]:
        value = checked_ratio(value)
        with self._lock:
            folder = self._folder
            try:
                if not available or folder is None:
                    raise SettingsUnavailable()
                write_atomic(folder / FILE_NAME, value)
            except Exception:
                log.warning("setting=device_fit write=failed")
                raise SettingsUnavailable() from None
            self._value, self.source = value, "RUNTIME"
        log.info("setting=device_fit source=RUNTIME")
        return value, "RUNTIME"
