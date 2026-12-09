"""雲端供應商啟停與連網搜尋開關的唯一保存點（provider-controls D3、D4、D8）。

載入成功前一律為不可用態（三家停用、搜尋關）；日誌只記固定欄位，不記檔案內容、路徑與例外訊息。
"""

import json
import logging
import os
import tempfile
import threading
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

from hybrid_gateway.storage_paths import secure_file

PROVIDERS = ("openai", "gemini", "anthropic")
FILE_NAME = "provider-controls.json"
MAX_BYTES = 1024
CONTROL_CODES = {"PROVIDER_DISABLED", "PROVIDER_CONTROLS_UNAVAILABLE"}
log = logging.getLogger("hybrid_gateway.settings")
request_log = logging.getLogger("hybrid_gateway.request")


class ControlsUnavailable(Exception):
    pass


class InvalidControls(Exception):
    pass


@dataclass(frozen=True)
class Snapshot:
    available: bool
    web_search: bool
    providers: MappingProxyType = field(default_factory=lambda: MappingProxyType({}))

    @classmethod
    def of(cls, data: dict) -> "Snapshot":
        return cls(True, data["web_search"], MappingProxyType(dict(data["providers"])))

    def enabled(self, provider: str) -> bool:
        return self.available and self.providers.get(provider) is True

    def view(self) -> dict:
        return {"web_search": self.web_search, "providers": {p: self.providers[p] for p in PROVIDERS}}


UNAVAILABLE = Snapshot(False, False, MappingProxyType({p: False for p in PROVIDERS}))
FACTORY = Snapshot(True, True, MappingProxyType({p: True for p in PROVIDERS}))


def parse(raw: bytes) -> Snapshot:
    if len(raw) > MAX_BYTES:
        raise InvalidControls()
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise InvalidControls() from None
    if not isinstance(data, dict) or set(data) != {"version", "web_search", "providers"}:
        raise InvalidControls()
    providers = data["providers"]
    if (
        type(data["version"]) is not int
        or data["version"] != 1
        or type(data["web_search"]) is not bool
        or not isinstance(providers, dict)
        or set(providers) != set(PROVIDERS)
        or any(type(value) is not bool for value in providers.values())
    ):
        raise InvalidControls()
    return Snapshot.of(data)


def write_atomic(path: Path, snapshot: Snapshot) -> None:
    data = json.dumps({"version": 1, **snapshot.view()}).encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".provider-controls.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        # 權限先落在暫存檔：ACL 不合時正式檔從未被替換（D3）。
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


class ProviderControls:
    def __init__(self):
        self._lock = threading.Lock()
        self._folder: Path | None = None
        # lifespan 未跑（或尚未跑完）前不得放行任何雲端（D4）。
        self._state = UNAVAILABLE

    def snapshot(self) -> Snapshot:
        with self._lock:
            return self._state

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
                self._state = parse(raw)
            except FileNotFoundError:
                if folder.is_dir():
                    self._state = FACTORY
                else:
                    self._fallback("UNREADABLE")
            except InvalidControls:
                self._fallback("INVALID")
            except Exception:
                self._fallback("UNREADABLE")

    def _fallback(self, reason: str) -> None:
        self._state = UNAVAILABLE
        log.warning("setting=provider_controls fallback=UNAVAILABLE reason=%s", reason)

    def update(self, data: dict, *, available: bool) -> Snapshot:
        snapshot = Snapshot.of(data)
        with self._lock:
            folder = self._folder
            try:
                if not available or folder is None:
                    raise ControlsUnavailable()
                write_atomic(folder / FILE_NAME, snapshot)
            except Exception:
                log.warning("setting=provider_controls write=failed")
                raise ControlsUnavailable() from None
            self._state = snapshot
        disabled = ",".join(p for p in PROVIDERS if not snapshot.providers[p]) or "none"
        log.info(
            "provider_controls web_search=%s disabled=%s", "on" if snapshot.web_search else "off", disabled
        )
        return snapshot


def audit_refusal(request_id: str, code: str, provider: str) -> None:
    """拒絕稽核只記請求 id、固定錯誤碼與列舉內供應商名。"""
    if code in CONTROL_CODES:
        request_log.info("id=%s code=%s provider=%s", request_id, code, provider)
