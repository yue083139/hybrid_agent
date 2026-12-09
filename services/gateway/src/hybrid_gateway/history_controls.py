"""刪除全部、保留期限清掃與 AOF 重寫（history-data-controls D3–D6、D10）。

只動 Redis 會話鍵、受管備份根下的 backup-* 與 AOF；金鑰庫、OS 金鑰環、
history:v1:settings 與 <data_dir>/settings/ 一律不碰。日誌只記計數與結果。
"""

import asyncio
import logging
import secrets
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime

from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_ops import OWNED, managed_root

SWEEP_INTERVAL = 3600
log = logging.getLogger("hybrid_gateway.history")


async def compact(backend):
    # purge 與清掃的重寫共用同一把鎖，避免兩次 BGREWRITEAOF 交錯使計數判定失準（D5）。
    async with backend.compaction_lock:
        return await backend.compact()


def remove_backups(root):
    """刪受管備份；沿用 prune_backups 的符號連結與父目錄檢查。回 ok／failed／none。"""
    if root is None or not root.exists():
        return "none"
    try:
        resolved = managed_root(root)
        targets = [item for item in root.iterdir() if OWNED.fullmatch(item.name)]
        if not targets:
            return "none"
        for item in targets:
            if item.is_symlink() or not item.is_dir() or item.resolve().parent != resolved:
                raise ValueError()
            if any(path.is_symlink() for path in item.rglob("*")):
                raise ValueError()
            shutil.rmtree(item)
        return "ok"
    except Exception:
        return "failed"


async def purge_all(backend, backups_root):
    """不解密、不經 store_for()：只要 Redis 可用即可清除（D4，提案輪紅隊 m1）。"""
    deleted = await backend.purge()
    backups = remove_backups(backups_root)
    compacted = await compact(backend)
    log.info(
        "id=%s action=purge deleted=%d backups=%s compacted=%s",
        secrets.token_hex(8),
        deleted,
        backups,
        str(compacted).lower(),
    )
    return {"deleted": deleted, "compacted": compacted, "backups": backups}


@dataclass
class SweepState:
    status: str = "never"
    at: datetime | None = None
    deleted: int = 0
    compacted: bool = False

    def public(self):
        return {
            "status": self.status,
            "at": self.at.isoformat() if self.at else None,
            "deleted": self.deleted,
            "compacted": self.compacted,
        }


class Sweeper:
    def __init__(self):
        self.state = SweepState()
        self.lock = asyncio.Lock()

    async def run(self, store_factory, *, force_compact=False):
        async with self.lock:
            backend = None
            try:
                store = store_factory()
                backend = store.backend
                result = await store.sweep()
            except HistoryError:
                result = None
            compacted = False
            if backend is not None and (force_compact or getattr(backend, "dirty", False)):
                compacted = await compact(backend)
            ok = result is not None and not result.failed
            # 有刪除或強制重寫卻沒證明完成，也算清掃未完全成功。
            if (force_compact or (result and result.deleted)) and not compacted:
                ok = False
            self.state = SweepState(
                status="ok" if ok else "failed",
                at=datetime.now(UTC),
                deleted=result.deleted if result else 0,
                compacted=compacted,
            )
            log.info(
                "id=%s action=retention_sweep deleted=%d skipped=%d status=%s",
                secrets.token_hex(8),
                self.state.deleted,
                result.skipped if result else 0,
                self.state.status,
            )
            return self.state

    async def loop(self, store_factory):
        await self.run(store_factory, force_compact=True)
        while True:
            await asyncio.sleep(SWEEP_INTERVAL)
            await self.run(store_factory)
