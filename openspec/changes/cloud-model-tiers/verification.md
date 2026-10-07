# 立卡證據與驗證

日期：2026-10-07。範圍：需求卡與矩陣；沒有實作、沒有改凍結契約、沒有消耗評審輪次。

## 倉內現況

在本卡工作樹執行：

```text
rg -n 'const \[cloudModel|對話只留在|請選擇模型' apps/web/src/App.tsx
19:  const [cloudModel, setCloudModel] = useState("");
64:          <p className="muted">對話只留在這個分頁，重新整理即清空。</p>
75:                <label>{PROVIDER_NAMES[provider]} 模型<select value={cloudModel} onChange={(e) => setCloudModel(e.target.value)} disabled={busy || !models?.length} required><option value="">請選擇模型</option>{models?.map((id) => <option key={id} value={id}>{id}</option>)}</select></label>}</div>
```

## 官方做法對標

知識時點為上述日期；以官方文件確認概念，不把文件當帳號真棧證據。

- [OpenAI GPT-6 指南](https://developers.openai.com/api/docs/guides/latest-model)：模型選取與推理 effort 分開；本卡依此以模型 ID 加設定建模。
- [Gemini thinking](https://ai.google.dev/gemini-api/docs/thinking)：推理能力隨模型而異；本卡須逐模型能力表與探針，不推論三家都可共用參數。
- Anthropic 精確模型與 medium 映射尚未驗證；列 tasks 0.1 的對標與探針工作，未完成不得定稿。

## 檢查

`openspec validate --all --strict --no-interactive`：

```text
Totals: 16 passed, 0 failed (16 items)
```

`openspec status --change cloud-model-tiers`：

```text
Progress: 4/4 artifacts complete
[x] proposal
[x] specs
[x] design
[x] tasks
```

四件套存在不等於准入完成：外部能力探針、成本實測、契約批准、提案與實作評審、產品驗收及合併態 make gate 均未跑。文件門禁結果於立卡收尾記錄。


## 純文件門禁實錄

執行 `make gate-docs`，退出碼 0：

```text
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 16 passed, 0 failed (16 items)
gate-agents: 0 處漂移
```

文件門禁綠；雙通道評審及產品全量門禁未跑，不宣稱兩卡可開工或可合入。
