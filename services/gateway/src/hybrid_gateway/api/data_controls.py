"""會話資料控制端點（history-data-controls）；須在 /{conversation_id} 路由之前註冊。"""

import json
import logging
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response

from hybrid_gateway import history_controls, history_export
from hybrid_gateway.api.conversations import store_for, store_for_app
from hybrid_gateway.conversation_models import ExportRequest, PurgeRequest, RetentionUpdate
from hybrid_gateway.history_errors import HistoryError

router = APIRouter(prefix="/v1/conversations")
CONFIRMATION = "DELETE_ALL_CONVERSATIONS"
log = logging.getLogger("hybrid_gateway.history")


def retention_body(request, state):
    return {
        "retention_days": state.days,
        "revision": state.revision,
        "last_sweep": request.app.state.sweeper.state.public(),
    }


@router.get("/retention")
async def get_retention(request: Request):
    return retention_body(request, await store_for(request).retention())


@router.put("/retention")
async def put_retention(body: RetentionUpdate, request: Request):
    store = store_for(request)
    state = await store.set_retention(
        body.retention_days, body.expected_revision, acknowledge=body.acknowledge_deletion is True
    )
    log.info(
        "id=%s action=retention_set days=%s",
        secrets.token_hex(8),
        state.days if state.days is not None else "none",
    )
    app = request.app
    await app.state.sweeper.run(lambda: store_for_app(app))
    return retention_body(request, state)


@router.post("/purge")
async def purge(body: PurgeRequest, request: Request):
    if body.confirmation != CONFIRMATION:
        raise HistoryError("HISTORY_CONFIRMATION_REQUIRED")
    app = request.app
    # 刻意不經 store_for()：金鑰不可用、設定鍵毀損或備份錯誤旗標時仍須可清除（D4）。
    backend = app.state.history.backend if app.state.history is not None else app.state.history_backend
    return await history_controls.purge_all(backend, app.state.settings.storage_paths.backups)


@router.post("/export")
async def export(body: ExportRequest, request: Request):
    if body.mode == "original" and body.confirm_plaintext is not True:
        raise HistoryError("HISTORY_CONFIRMATION_REQUIRED")
    conversations = await store_for(request).visible()
    now = datetime.now(UTC)
    payload = json.dumps(
        history_export.build_export(conversations, body.mode, now), ensure_ascii=False
    ).encode("utf-8")
    log.info(
        "id=%s action=export mode=%s conversations=%d",
        secrets.token_hex(8),
        body.mode,
        len(conversations),
    )
    return Response(
        payload,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{history_export.filename(body.mode, now)}"'},
    )
