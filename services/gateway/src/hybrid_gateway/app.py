import asyncio
import logging
import secrets
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from hybrid_gateway import __version__
from hybrid_gateway.api.conversations import HistoryGuard, store_for_app
from hybrid_gateway.api.conversations import router as conversations_router
from hybrid_gateway.api.data_controls import router as data_controls_router
from hybrid_gateway.api.device_fit import router as device_fit_router
from hybrid_gateway.api.instructions import router as instructions_router
from hybrid_gateway.api.keys import KeyMediaGuard
from hybrid_gateway.api.keys import router as keys_router
from hybrid_gateway.api.provider_controls import router as provider_controls_router
from hybrid_gateway.api.rules import load_rules
from hybrid_gateway.api.rules import router as rules_router
from hybrid_gateway.api.settings import router as settings_router
from hybrid_gateway.api_guard import OriginGuard, validation_no_echo
from hybrid_gateway.config import Settings, get_settings
from hybrid_gateway.device_fit_setting import DeviceFitSetting
from hybrid_gateway.egress import (
    DispatchFailure,
    answers_locally,
    dispatch,
    prepare_stream,
    provider_metadata,
    run_stream,
)
from hybrid_gateway.history_controls import Sweeper
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_ops import prune_backups
from hybrid_gateway.history_redis import RedisBackend
from hybrid_gateway.instructions import (
    VerdictCache,
    attachment_for,
    instructions_status,
    read_instructions,
    reserved_text,
)
from hybrid_gateway.master_key import VaultUnavailable, acquire_master_key
from hybrid_gateway.models import (
    ChatRequest,
    ChatResponse,
    ClassifyRequest,
    ClassifyResponse,
    CloudProvider,
    ProviderConnection,
    ProviderModels,
)
from hybrid_gateway.ollama_client import OllamaClient
from hybrid_gateway.provider_controls import ProviderControls, audit_refusal
from hybrid_gateway.risk import OverrideRejected, apply_override, classify
from hybrid_gateway.runtime_settings import RiskActionSetting
from hybrid_gateway.storage_lock import LifecycleLock
from hybrid_gateway.storage_paths import secure_directory
from hybrid_gateway.streaming import StreamFailure, generation_response
from hybrid_gateway.vault import Vault

# src/hybrid_gateway/app.py → 倉根 apps/web/dist（npm run build 產出）
DEFAULT_WEB_DIST = Path(__file__).resolve().parents[4] / "apps" / "web" / "dist"


def create_app(
    web_dist: Path | None = DEFAULT_WEB_DIST,
    *,
    settings: Settings | None = None,
    ollama_transport=None,
    vault: Vault | None = None,
    history=None,
) -> FastAPI:
    settings = settings or get_settings()
    ollama = OllamaClient(settings.ollama_base_url, settings.ollama_classifier_model, ollama_transport)

    @asynccontextmanager
    async def lifespan(app):
        lock = LifecycleLock()
        settings_folder = None
        try:
            lock.acquire()
            paths = settings.storage_paths
            secure_directory(paths.root)
            secure_directory(paths.vault.parent)
            secure_directory(paths.backups)
            if paths.vault.with_name(paths.vault.name + ".migration-incomplete").exists():
                raise VaultUnavailable()
            # 只有本次通過 secure_directory 的設定目錄才可把「檔不存在」視為預設（D3）。
            settings_folder = secure_directory(paths.settings)
            try:
                prune_backups(paths.backups)
            except HistoryError:
                app.state.history_backup_error = True
        except VaultUnavailable:
            app.state.storage_available = False
            app.state.vault = None
            settings_folder = None
        app.state.risk_action.load(settings_folder)
        app.state.provider_controls.load(settings_folder)
        app.state.device_fit.load(settings_folder)
        if app.state.vault is None and app.state.storage_available:
            try:
                if not settings.vault_path.is_file():
                    raise VaultUnavailable()
                app.state.vault = Vault(settings.vault_path, acquire_master_key(settings.master_key))
            except VaultUnavailable:
                app.state.vault = None
        warmup = asyncio.create_task(ollama.warmup())
        # 啟動即清掃並重寫一次，之後每小時；失敗只記狀態，不阻塞服務（D3、D5）。
        sweeping = (
            asyncio.create_task(app.state.sweeper.loop(lambda: store_for_app(app)))
            if app.state.storage_available
            else None
        )
        # 先啟動 HTTP；預熱中 readyz 為 503，不阻塞行程存活端點。
        await asyncio.sleep(0)
        try:
            yield
        finally:
            for generation in list(app.state.generations):
                generation.cancel()
            await asyncio.gather(*app.state.generations, return_exceptions=True)
            warmup.cancel()
            if sweeping is not None:
                sweeping.cancel()
                with suppress(asyncio.CancelledError):
                    await sweeping
            with suppress(asyncio.CancelledError):
                await warmup
            try:
                await ollama.client.aclose()
                await app.state.history_backend.close()
                if app.state.history is not None:
                    await app.state.history.backend.close()
            finally:
                lock.release()

    app = FastAPI(title="hybrid_agent gateway", version=__version__, lifespan=lifespan)
    app.state.ollama = ollama
    app.state.settings = settings
    app.state.risk_action = RiskActionSetting(settings)
    app.state.provider_controls = ProviderControls()
    # 非安全設定，只供下次 make dev 推薦讀取；判定與路由不得讀（device-fit-classifier D6）。
    app.state.device_fit = DeviceFitSetting()
    app.state.instructions_cache = VerdictCache()
    app.state.vault = vault
    app.state.history = history
    app.state.sweeper = Sweeper()
    app.state.history_backup_error = False
    app.state.storage_available = True
    app.state.history_backend = RedisBackend(settings.history_redis_port)
    # 串流生成工作的強參照，結束即移除；關機時一併取消（streaming-replies D5）。
    app.state.generations = set()
    app.add_middleware(KeyMediaGuard)
    app.add_middleware(OriginGuard, settings=settings)
    app.add_middleware(HistoryGuard, settings=settings)
    app.add_exception_handler(RequestValidationError, validation_no_echo)
    app.include_router(keys_router)
    app.include_router(rules_router)
    app.include_router(settings_router)
    app.include_router(provider_controls_router)
    app.include_router(device_fit_router)
    app.include_router(instructions_router)
    # 資料控制的固定路徑須先於 /{conversation_id}，否則 GET /retention 會被當成會話 ID 驗證。
    app.include_router(data_controls_router)
    app.include_router(conversations_router)

    @app.exception_handler(HistoryError)
    async def history_error(request, error):
        return JSONResponse({"code": error.code}, status_code=error.status)

    @app.exception_handler(VaultUnavailable)
    async def vault_unavailable(request, error):
        return JSONResponse(
            {"code": "VAULT_UNAVAILABLE"}, status_code=503, headers={"Cache-Control": "no-store"}
        )

    @app.exception_handler(DispatchFailure)
    async def dispatch_failure(request, error):
        return JSONResponse({"code": error.code}, status_code=error.status)

    async def metadata(provider):
        try:
            return await provider_metadata(
                provider, vault=app.state.vault, controls=app.state.provider_controls
            )
        except DispatchFailure as error:
            audit_refusal(secrets.token_hex(8), error.code, provider)
            raise

    @app.get("/v1/providers/{provider}/models", response_model=ProviderModels)
    async def provider_models(provider: CloudProvider, response: Response):
        models = await metadata(provider)
        response.headers["Cache-Control"] = "no-store"
        return ProviderModels(provider=provider, models=models)

    @app.post("/v1/providers/{provider}/test", response_model=ProviderConnection)
    async def provider_test(provider: CloudProvider, request: Request, response: Response):
        if await request.body():
            return JSONResponse({"detail": [{"loc": ["body"], "type": "extra_forbidden"}]}, status_code=422)
        await metadata(provider)
        response.headers["Cache-Control"] = "no-store"
        return ProviderConnection(provider=provider, connected=True)

    @app.get("/readyz")
    def readyz():
        return (
            {"status": "ok", "version": __version__}
            if ollama.ready
            else JSONResponse({"code": "NOT_READY"}, status_code=503)
        )

    @app.post("/v1/classify", response_model=ClassifyResponse)
    async def classify_request(body: ClassifyRequest):
        decision = await classify(
            body.text, ollama, app.state.risk_action.current(), rules=load_rules(app.state)
        )
        return decision.result

    async def prepare_chat(body: ChatRequest):
        """JSON 與串流入口共用的前置流程（streaming-replies D1）；覆寫被拒時拋 OverrideRejected。"""
        rules = load_rules(app.state)
        # 指示只讀一次：遮罩避讓與附帶用同一份，避免兩次讀取之間被改寫（D5）。
        loaded = read_instructions(app.state)
        reserved = reserved_text(loaded)
        decision = await classify(
            body.message,
            ollama,
            app.state.risk_action.current(),
            rules=rules,
            marks=body.marks,
            reserved=reserved,
        )
        original_reason = decision.result.reason_code
        decision, overridden = apply_override(
            decision, body.message, body.marks, body.override, body.target, reserved=reserved
        )
        literals = tuple(
            tuple(dict.fromkeys(body.message[m.start : m.end] for m in body.marks if m.action == action))
            for action in ("MASK", "BLOCK")
        )
        attachment = await attachment_for(
            app.state,
            ollama,
            rules,
            loaded,
            decision,
            body.message,
            will_answer=decision.result.level in {"SAFE", "SENSITIVE"}
            or answers_locally(decision.result, body.target),
            marks=literals,
        )
        request_id = secrets.token_hex(8)
        if overridden:
            # 出境前就記：供應商失敗時內容可能已送達，稽核不能依賴出境成功。
            # 稽核只記這幾欄；原文、標記片段、雜湊與確認詞一律不記。
            logging.getLogger("hybrid_gateway.request").info(
                "id=%s override=true mode=%s original_reason=%s categories=%s route=%s instructions=%s",
                request_id,
                body.override.mode,
                original_reason,
                ",".join(decision.result.categories),
                decision.result.route,
                instructions_status(attachment, decision.result.route),
            )
        return decision, attachment, request_id

    def result_line(request_id, result, suffix=""):
        logging.getLogger("hybrid_gateway.request").info(
            "id=%s level=%s categories=%s reason_code=%s route=%s instructions=%s" + suffix,
            request_id,
            result.level,
            ",".join(result.categories),
            result.reason_code,
            result.route,
            result.instructions_status,
            *(("true" if result.stopped else "false",) if suffix else ()),
        )

    @app.post("/v1/chat", response_model=ChatResponse)
    async def chat(body: ChatRequest):
        try:
            decision, attachment, request_id = await prepare_chat(body)
        except OverrideRejected as e:
            return JSONResponse({"code": e.code}, status_code=e.status)
        try:
            result = await dispatch(
                decision,
                body.message,
                body.target,
                ollama,
                vault=app.state.vault,
                controls=app.state.provider_controls,
                instructions=attachment,
            )
        except DispatchFailure as e:
            # 與覆寫稽核行共用請求 id：覆寫後遇停用時，稽核記下實際的拒絕結果。
            audit_refusal(request_id, e.code, body.target.provider)
            return JSONResponse({"code": e.code}, status_code=e.status)
        result_line(request_id, result)
        return result

    @app.post("/v1/chat/stream", response_model=None)
    async def chat_stream(body: ChatRequest):
        """判定與出境前置檢查在 200 之前，錯誤同 /v1/chat 為 JSON；之後逐段（D1、D4、D5）。"""
        try:
            decision, attachment, request_id = await prepare_chat(body)
        except OverrideRejected as e:
            return JSONResponse({"code": e.code}, status_code=e.status)
        try:
            plan = await prepare_stream(
                decision,
                body.message,
                body.target,
                vault=app.state.vault,
                controls=app.state.provider_controls,
                instructions=attachment,
            )
        except DispatchFailure as e:
            audit_refusal(request_id, e.code, body.target.provider)
            return JSONResponse({"code": e.code}, status_code=e.status)

        async def generation(sink, stop):
            try:
                result = await run_stream(
                    plan, body.target, ollama, controls=app.state.provider_controls, sink=sink, stop=stop
                )
            except DispatchFailure as e:
                audit_refusal(request_id, e.code, body.target.provider)
                return "error", {"code": e.code}
            except StreamFailure as e:
                logging.getLogger("hybrid_gateway.request").info(
                    "id=%s stream=true error=%s", request_id, e.code
                )
                return "error", {"code": e.code}
            result_line(request_id, result, " stream=true stopped=%s")
            return "done", result.model_dump(mode="json")

        return generation_response(app, generation)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        # 只回報行程存活；Ollama 可達性屬就緒檢查，由 risk-gate-mvp 卡定義 /readyz
        return {"status": "ok", "version": __version__}

    # 前端與 API 同源供應（web-console 決策 1）。不在 / 掛 StaticFiles：它會吞掉所有未命中的路徑，
    # 使 create_app 之後才註冊的 /v1 路由在前端建置過的機器上一律 404（CI 不建置前端，測不出來）
    index = web_dist / "index.html" if web_dist is not None else None
    if index is not None and index.is_file():
        assets = web_dist / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=assets), name="web-assets")

        @app.get("/", include_in_schema=False)
        def web_index() -> FileResponse:
            return FileResponse(index)

    return app


app = create_app()
