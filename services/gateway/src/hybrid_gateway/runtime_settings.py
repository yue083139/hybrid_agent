"""高危處置的唯一取值點（settings-risk-action D1～D5）。

生效值只取自固定列舉；日誌只記固定欄位，不記檔案內容、路徑與例外訊息（OSError 訊息含使用者目錄）。
"""

import json
import logging
import os
import tempfile
import threading
from contextlib import suppress
from pathlib import Path

ACTIONS = ("LOCAL", "BLOCK")
FILE_NAME = "high-risk-action.json"
MAX_BYTES = 1024
log = logging.getLogger("hybrid_gateway.settings")


class SettingLocked(Exception):
    pass


class SettingsUnavailable(Exception):
    pass


class InvalidSetting(Exception):
    pass


def _open(path: Path):
    return open(path, "rb")


def read_value(path: Path) -> str:
    with _open(path) as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise InvalidSetting()
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise InvalidSetting() from None
    if not isinstance(data, dict) or set(data) != {"version", "value"}:
        raise InvalidSetting()
    version, value = data["version"], data["value"]
    if type(version) is not int or version != 1 or not isinstance(value, str) or value not in ACTIONS:
        raise InvalidSetting()
    return value


def write_atomic(path: Path, value: str) -> None:
    data = json.dumps({"version": 1, "value": value}).encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".high-risk-action.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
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


class RiskActionSetting:
    """環境變數有設即鎖定；否則以 lifespan 讀入的設定檔為準，未讀或讀不出一律 BLOCK。"""

    def __init__(self, settings):
        self._lock = threading.Lock()
        self._folder: Path | None = None
        if "high_risk_action" in settings.model_fields_set:
            self._value, self.source = settings.high_risk_action, "ENV"
        else:
            # lifespan 未跑（或尚未跑完）前不得落回預設 LOCAL（D3）。
            self._value, self.source = "BLOCK", "FALLBACK"

    def current(self) -> str:
        value = self._value
        return value if value in ACTIONS else "BLOCK"

    def snapshot(self) -> tuple[str, str]:
        with self._lock:
            return self.current(), self.source

    def load(self, folder: Path | None) -> None:
        """lifespan 於 secure_directory 成功後呼叫；folder 為 None 表示資料根不可用。"""
        with self._lock:
            self._folder = folder
            if self.source == "ENV":
                return
            if folder is None:
                self._fallback("UNREADABLE")
                return
            try:
                value = read_value(folder / FILE_NAME)
            except FileNotFoundError:
                # 父目錄不在時 open 也拋 FileNotFoundError，不能單憑例外型別判定「沒存過」。
                if folder.is_dir():
                    self._value, self.source = "LOCAL", "DEFAULT"
                else:
                    self._fallback("UNREADABLE")
                return
            except InvalidSetting:
                self._fallback("INVALID")
                return
            except Exception:
                self._fallback("UNREADABLE")
                return
            self._value, self.source = value, "RUNTIME"

    def _fallback(self, reason: str) -> None:
        self._value, self.source = "BLOCK", "FALLBACK"
        log.warning("setting=high_risk_action fallback=BLOCK reason=%s", reason)

    def update(self, body, *, available: bool) -> None:
        value = body.high_risk_action
        if value not in ACTIONS:
            raise ValueError()
        if self.source == "ENV":
            log.info("setting=high_risk_action rejected=SETTING_LOCKED")
            raise SettingLocked()
        with self._lock:
            folder = self._folder
            try:
                if not available or folder is None:
                    raise SettingsUnavailable()
                write_atomic(folder / FILE_NAME, value)
            except Exception:
                log.warning("setting=high_risk_action write=failed")
                raise SettingsUnavailable() from None
            old = self.current()
            self._value, self.source = value, "RUNTIME"
        log.info("setting=high_risk_action old=%s new=%s source=RUNTIME", old, value)
