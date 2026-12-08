# dev-environment-doctor — design v0.2

## 決策

| 決策 | 理由與代價 | 證偽方式／證據 |
|---|---|---|
| D1：診斷以工作流 profile 分類依賴；`dev` 依據 `make dev`、`ops/dev.py`，`gate-pr`／`gate-eval` 依據相應 Makefile 目標 | 讓單一輸出能顯示不同工作流的阻塞；代價是新增或變更目標時須同步清單 | `rg -n -C 2 'dev:|gate-pr:|gate-eval:|gate-openspec:|Bootstrap\(|build_web\(|ensure_history\(' Makefile ops/dev.py` → 原樣輸出見本節下方；`ops/tests/test_doctor.py` 逐項覆蓋每個 profile |
| D2：Ollama 屬 `make dev` 與 `gate-eval` 的必要條件；`make dev` 可沿用安全本機端點，否則必須找到且能讀取 Ollama 啟動器；Windows 查找與 `ops/dev.py` 共用相同後備路徑 | 符合既有全棧啟動與真棧評估；代價是啟動器可讀只證明檔案可讀，不保證服務一定啟動或模型一定載入，仍由原流程驗證 | `ops/dev.py` 的 `ollama_executable()` 與 `spawn_owned([ollama_executable(), "serve"])` 原樣摘錄見本節下方；探針實際開啟 fallback 檔讀 1 byte，輸出 `dev.ollama_service=UNSAFE`、`dev.ollama_launcher=UNREADABLE`；新增 profile 替身測試驗證安全、無服務、不安全服務及啟動器查找三態 |
| D3：`gate-pr` 依賴 OpenSpec CLI；缺少時只標示該 profile 阻塞，不影響 `dev` | OpenSpec 驗證由 `gate-docs` 納入 `gate-pr`，但不由 `make dev` 呼叫；代價是同一工具對不同工作流結果不同 | `Makefile` 原樣摘錄完整顯示 `gate-openspec`、`gate-docs`、`gate-pr` 呼叫鏈；新增測試證明 profile 獨立 |
| D4：檢查本機 Python `tempfile` 建立、寫入、讀回及清理；暫存位置和 uv 快取位置可寫性各自用唯一短暫目錄檢查，`uv python find 3.12` 改用獨立暫存快取 | 對準 Python 測試、worker 與 uv 的實際執行能力；代價是需要建立並清除短暫探針目錄 | `probes/dev_environment_doctor_probe.py`；原樣輸出 `dev.uv_python_3_12=AVAILABLE`、`dev.uv_cache=UNWRITABLE`、`tempfile_write_cleanup=PASS` 見結果檔；錯誤只回報狀態，不寫使用者路徑 |
| D5：診斷不自動安裝、啟動、停止、下載或預熱 | 避免把檢查變成系統變更或隱性網路動作；代價是使用者需執行輸出的修復指令 | 屬取捨：環境修復必須由開發者明確執行，理由是保留服務與持久資料控制權 |
| D6：以固定欄位回報 profile、狀態、原因與單一修復指令，不回顯例外全文或環境變數 | 避免診斷洩漏憑證或使用者資料 | `ops/tests/test_doctor.py` 注入含合成金鑰的例外訊息，斷言輸出不含例外內容及金鑰 |

## 架構與落點

新增 `ops/doctor.py` 作為唯讀檢查協調器，接受 `dev`、`gate-pr`、`gate-eval` profile；不 profile 時顯示全部。Makefile `doctor` 列所有 profile，`dev` 在任何子程序啟動前執行 `dev` profile。依賴檢查和啟動前置共用命令查找、路徑與本機端點函式，避免分級規則分叉；必要檢查失敗的 profile 退出非 0。診斷格式採繁體中文，列出 profile、狀態、阻塞原因與單一修復指令；不得改變 gate 退出碼或重寫其結果。Windows Ollama 後備路徑需與 `ops/dev.py` 一致；權限錯誤顯示為不可讀，不得誤報成已不存在。Redis 不可用時，只有預設埠且 Docker daemon 狀態通過才可視為可啟動。

不新增第三方套件，不讀取或輸出 `.env` 內容，不呼叫雲端供應商、不修改契約與資料庫。

## 依賴盤點證據

`Makefile` 原樣摘錄：

~~~make
gate-openspec: ## openspec 卡與規格嚴格驗證
	openspec validate --all --strict --no-interactive

gate-docs: gate-zh-hant gate-secrets gate-openspec gate-agents ## 純文件批的門禁

gate-pr: lint test gate-docs ## PR 門禁（B/C 檔）

gate-eval: ## 合成評估集與真本機 Ollama（須停用雲端）；逐條核對 risk-gate-mvp D6 門檻
	$(GW) python ops/gate_eval.py
~~~

`ops/dev.py` 原樣摘錄：

~~~python
settings = get_settings()
check_ports(settings)
build_web()
ensure_history(settings)
boot = Bootstrap(settings)
boot.prepare()
gateway = GatewayReloader(settings)
frontend = spawn_owned(frontend_command(), cwd=ROOT / "apps/web", env=development_env(settings))
~~~

`ops/dev.py` Redis fallback 原樣摘錄：

~~~python
if not port_open(settings.history_redis_port):
    if settings.history_redis_port != 16379:
        raise DevFailure("自訂會話 Redis 埠尚未啟動，請先備妥對應的本機服務。")
    docker = shutil.which("docker")
    if docker is None:
        raise DevFailure("會話 Redis 尚未啟動，請先安裝並啟動 Docker。")
    run_checked([docker, "compose", "-f", str(ROOT / "ops/history-compose.yaml"), "up", "-d"], ...)
~~~

`Bootstrap.prepare()` 安全檢查原樣摘錄：

~~~python
status = self.request("/api/status")
if not isinstance(status.get("cloud"), dict) or status["cloud"].get("disabled") is not True:
    raise DevFailure("現有 Ollama 未停用雲端；請退出 Ollama 應用程式後重新執行 make dev。")
~~~

`ops/dev.py` Ollama 啟動器查找原樣摘錄：

~~~python
def ollama_executable():
    executable = shutil.which("ollama")
    if executable is None and os.name == "nt":
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
        if candidate.is_file():
            executable = str(candidate)
    if executable is None:
        raise DevFailure("找不到 Ollama，請先安裝後重新執行 make dev。")
    return executable

self.process = spawn_owned(
    [ollama_executable(), "serve"],
    env=env,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
)
~~~

`Bootstrap.prepare()` 呼叫 `/api/version`、`/api/status`、`/api/tags`、`/api/show` 及本機分類器預熱；現有 `make dev` 會先建置 Web、確認 Redis，再執行 Ollama 檢查，因此本卡將唯讀 `dev` profile 前置移到任何建置與服務啟動之前。安全 Ollama 端點檢查沿用既有 loopback `/api/status` GET，不呼叫雲端、不下載或預熱模型。此為程式現況證據，不當作產品測試結果。
`python probes/dev_environment_doctor_probe.py` 原樣輸出見 `probes/results/dev-environment-doctor-probe.txt`。目前結果包含 Ollama 雲端未停用、Windows Ollama fallback `UNREADABLE`、預設 Redis 埠未就緒且 Docker daemon 不可用、uv 快取不可寫；隔離快取中的 Python 3.12 查找及 Python tempfile 寫入／清理通過。探針只記固定狀態，不記錄個人路徑、原始錯誤或設定值。
