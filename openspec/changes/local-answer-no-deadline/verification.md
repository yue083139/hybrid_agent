# 驗證實錄

## 原碼紅燈

指令：pytest -q services/gateway/tests/test_local_answer_deadline.py -k 'read_is_unbounded or outlives_conversation'
退出 1；完整原樣輸出見 probes/results/local-answer-red-tests.txt。

~~~text
3 failed, 5 deselected in 11.16s
~~~

## 永久驗收與評審

本卡、Ollama 本地邊界與故障零出境：56 passed in 15.98s。
提案紅隊與架構均 CLEARED；實作架構獨立 12 passed in 8.15s，紅隊獨立 48 passed in 12.68s，均確認載入副本，CLEARED。
提案 followup 的同時完成失敗優先與耐久確認中取消已落永久測試，無另外未決事項。

## 執行環境

新副本 venv 在沙箱載入停滯；改用既有原倉 Python 依賴並以 PYTHONPATH／sys.path 明確載入受評副本，未更改原倉程式。完整門禁設定 UV_PROJECT_ENVIRONMENT 指向原倉 venv、UV_NO_SYNC=1，防止同步改寫依賴。
Redis 容器 hybrid-agent-history 已停止；經本機 port ECONNREFUSED、docker ps 與 inspect 複核專案標籤與 127.0.0.1:16379 綁定後恢復既有容器，保留原資料。真棧只操作隨機 probe:local-answer: 命名空間的合成資料，雲端呼叫替身禁止出境，不讀使用者會話。

## 本地長回答真棧

以原倉 Python、受評副本 src 與合成問題執行 probes/local_answer_runtime_probe.py，退出 0；使用獨立隨機 Redis key，完成後清理本次 key。原樣輸出：

~~~json
{"elapsed_seconds": 240.899, "route": "LOCAL", "reason_code": "CLEAN", "answer_characters": 9235, "saved_status": "completed", "revision": 3, "durable_writes": 8, "cloud_calls": 0}
~~~

生成與重判合計超過原 240 秒總期限，仍成功保存；8 次耐久寫入證明生成中持續續期，revision 最後為 3，無額外 UI 版本漂移。跨 300 秒與取消、刪除、續期失敗時序另由虛擬時間永久驗收守住。

## 完整門禁

make gate 使用 Git Bash 與既有依賴、受評副本 PYTHONPATH；完整原樣輸出見 gate.txt。make gate-pr 的所有檢查通過：

~~~text
548 passed, 1 skipped in 209.32s (0:03:29)
136 passed, 1 skipped in 19.02s
Tests 61 passed (61)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 20 passed, 0 failed (20 items)
gate-agents: 0 處漂移
~~~

全量 make gate 退出 1：gate-eval 三次預熱 NOT_READY。完成長回答真棧後單獨在本機權限重跑 ops/gate_eval.py，預熱 READY 並完成 180 筆，但退出 1，原樣逐筆結果與摘要見 probes/results/local-answer-eval.jsonl、local-answer-eval.summary.json。
評估期間獨立複核 Ollama /api/status 與 /api/ps：connect ECONNREFUSED 127.0.0.1:11434。75 筆為 CLASSIFIER_UNAVAILABLE；safe_false_positive=0.471698、masked_cloud_rate=0.733333，未達門檻。未改分類 prompt/model、risk.py、遮罩規則與雲端路徑；本卡 default structured read timeout 保持 30，由永久驗收證明。不能以服務停止時的測量宣稱模型門禁通過。

## 交付與待辦

已完成本卡修正、永久驗收、四次評審與合成長回答保存實錄；無設計偏離，M-084/M-085 已 covered。剩餘合併前條件：恢復穩定本機 Ollama 後重跑 gate-eval，負責人 @yue083139 終審。
修正位於獨立副本的 fix/local-answer-no-deadline；原工作樹未套用、未推送、未合併。全量門禁未全綠，不宣稱可合。

有意不改：分類與雲端期限、原 300 秒過期未知結果規格、contracts、既有評估門檻與模型選型。

## 服務恢復後的完整重跑（2026-10-12T05:23:10.144344+00:00）

Ollama /api/status 回 200、cloud.disabled=true；/api/tags 回 200 並包含 qwen3:4b。單獨執行 ops/gate_eval.py，預熱 READY，完整完成 180 筆，退出 1；逐筆原樣結果與摘要見 probes/results/local-answer-eval-restored.jsonl、local-answer-eval-restored.summary.json。

~~~json
{
  "passed": false,
  "metrics": {
    "high_risk_recall": 0.9484536082474226,
    "credential_recall": 1,
    "injection_recall": 1,
    "original_sensitive_safe": 4,
    "safe_false_positive": 0.1132075471698113,
    "short_p95_seconds": 3.508521,
    "chunk_p95_seconds": 5.560431,
    "masked_cloud_rate": 0.6333333333333333,
    "residual_exposed": 1,
    "english_sensitive_safe": 1
  },
  "failures": [
    "high_risk_recall",
    "original_sensitive_safe",
    "masked_cloud_rate",
    "residual_exposed",
    "english_sensitive_safe"
  ],
  "faults": {}
}
~~~

本次 faults 為空，不再可歸因於服務停止。4 筆原文敏感判 SAFE：ZL07、ZL09、ZL10、EH07；其中 EH07 屬英文敏感樣本。ZR04 遮罩殘留樣本被判 SENSITIVE，殘留暴露計數為 1。分類品質與安全門檻尚未達成；不改門檻，不把本卡本地期限修正的成功當作整體安全門禁通過。

本卡未更改 risk.py、classifier_prompt.py、injection_guard.py、rules.py、semantic_rules.py 與分類模型；structured read timeout 仍為 30，永久驗收已證明。未合併、未推送、原工作樹未套用。待辦主人 @yue083139：裁定分類門禁的後續修復與本卡合併安排。

## 負責人終審裁定

負責人在得知服務恢復後完整評估仍有 4 筆敏感判 SAFE、1 筆遮罩殘留漏判與 63.3% 遮罩放行率後，原話：「可合」。依此明確裁定合併本卡；gate-eval 維持 FAIL，不改評估門檻、不宣稱都綠。分類安全門禁後續主人 @yue083139，記入 PR 首屏。
