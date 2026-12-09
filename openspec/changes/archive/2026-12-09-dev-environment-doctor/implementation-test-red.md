# 實作前紅燈紀錄

執行：`$env:UV_CACHE_DIR = "$PWD\.uv-cache-doctor"; uv run --project services/gateway pytest -q ops/tests/test_doctor.py`

原樣錯誤摘要：`FileNotFoundError: [Errno 2] No such file or directory: 'C:\\Users\\user\\hybrid_agent\\ops\\doctor.py'`

判定：新增的 profile 與啟動前置測試在實作前因 `ops/doctor.py` 尚不存在而無法收集；完成實作後同一組測試轉綠。
