"""偏好回答語言的唯一取值點（answer-language D1、D2、D7）。

與高危處置設定同口徑（版本化 JSON、原子寫入），但取值集合不同、沒有環境變數鎖，故不共用 runtime_settings。
日誌只記列舉值與固定原因碼，不記檔案內容、路徑與例外訊息。
"""

import json
import logging
import os
import tempfile
import threading
from contextlib import suppress
from pathlib import Path

from hybrid_gateway.runtime_settings import InvalidSetting, SettingsUnavailable

LANGUAGES = ("NONE", "ZH_HANT", "ZH_HANS", "EN")
FILE_NAME = "answer-language.json"
MAX_BYTES = 1024
log = logging.getLogger("hybrid_gateway.settings")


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
    if type(version) is not int or version != 1 or not isinstance(value, str) or value not in LANGUAGES:
        raise InvalidSetting()
    return value


def write_atomic(path: Path, value: str) -> None:
    data = json.dumps({"version": 1, "value": value}).encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".answer-language.", suffix=".tmp")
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


class AnswerLanguageSetting:
    """lifespan 讀入前與讀不出時一律 NONE（FALLBACK）：讀不出的偏好不得變成任何一句提示。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._folder: Path | None = None
        self._value, self.source = "NONE", "FALLBACK"

    def current(self) -> str:
        value = self._value
        return value if value in LANGUAGES else "NONE"

    def snapshot(self) -> tuple[str, str]:
        with self._lock:
            return self.current(), self.source

    def load(self, folder: Path | None) -> None:
        with self._lock:
            self._folder = folder
            if folder is None:
                self._fallback("UNREADABLE")
                return
            try:
                value = read_value(folder / FILE_NAME)
            except FileNotFoundError:
                # 父目錄不在時 open 也拋 FileNotFoundError，不能單憑例外型別判定「沒存過」。
                if folder.is_dir():
                    self._value, self.source = "NONE", "DEFAULT"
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
        self._value, self.source = "NONE", "FALLBACK"
        log.warning("setting=answer_language fallback=NONE reason=%s", reason)

    def update(self, value: str, *, available: bool) -> None:
        if value not in LANGUAGES:
            raise ValueError()
        with self._lock:
            folder = self._folder
            try:
                if not available or folder is None:
                    raise SettingsUnavailable()
                write_atomic(folder / FILE_NAME, value)
            except Exception:
                log.warning("setting=answer_language write=failed")
                raise SettingsUnavailable() from None
            old = self.current()
            self._value, self.source = value, "RUNTIME"
        log.info("setting=answer_language old=%s new=%s source=RUNTIME", old, value)
