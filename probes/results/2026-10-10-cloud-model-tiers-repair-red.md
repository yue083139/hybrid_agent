# 修正前負例實錄

日期：2026-10-10（執行機器 UTC 為 2026-10-09）。

指令：services/gateway/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider services/gateway/tests/test_model_capability_probe_cli.py

原樣摘要：

```text
4 failed, 2 passed in 12.17s
```

四個負例依序為上游 429、搜尋失敗、medium 失敗及缺少搜尋欄位，均得到 assert 0 == 1。

指令：node node_modules/vitest/vitest.mjs run src/ModelSelection.test.tsx（apps/web 下）

原樣摘要：

```text
AssertionError: expected null to be 'openai-other' // Object.is equality
 Test Files  1 failed (1)
      Tests  1 failed | 7 passed (8)
```

失敗落於 ModelSelection.test.tsx 的 localStorage 模型 ID 斷言；失效回退測試原已通過，依負責人裁定保留此行為。
