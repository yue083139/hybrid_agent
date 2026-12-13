# 任務

## 1. 先寫驗收
- [x] 1.1 `LocalModelExplore.test.tsx`：會話頁與臨時對話皆有「探索其他模型」連結，`href` 為 `https://ollama.com/search`、`target=_blank`、`rel` 含 `noopener`、`noreferrer`、`nofollow`；說明含 `ollama pull` 與「雲端模型與僅向量化的模型不會出現在清單」（M-215）

## 2. 實作
- [x] 2.1 `LocalModelSelect.tsx`、`App.css`（決策 1、4）

## 3. 驗證
- [x] 3.1 變異實錄：拿掉 `noreferrer` ⇒ 1 failed；全套 305 passed
- [ ] 3.2 `make gate-pr` exit 0
- [ ] 3.3 實作輪對抗通道評審
- [ ] 3.4 真瀏覽器實看（負責人）
