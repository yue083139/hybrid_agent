## Purpose

版本：v0.2

提供雲端文字對話模型的主力與封存分組，讓使用者選定廠商即可開始使用經驗證的主力模型與中等推理設定，同時保留其他模型與手動覆寫，並在帳號權限或模型能力不符時呈現可理解的狀態。

## ADDED Requirements

### Requirement: 主力與其他模型分組

介面 SHALL 將可用文字對話模型分為「主力模型」及「其他模型（封存）」，主力常駐，其他預設以 slide 收合。策展主力 SHALL 為 OpenAI `gpt-6.1-sol`、Gemini `gemini-3.8-flash`、Anthropic `claude-sonnet-5-5`，各為供應商優先序 1；未列入策展表的新模型 MUST 預設歸入其他模型。封存不代表刪除或無法選取。收合內容 MUST 不佔清單高度、不接受鍵盤焦點；減少動態效果設定 MUST 被尊重。

#### Scenario: 預設收起與手動展開
- **WHEN** 使用者選擇雲端廠商並成功取得清單
- **THEN** 主力區可見，其他區收合；展開後可選其他模型，收合後仍顯示目前選取值

#### Scenario: 鍵盤收合與焦點移轉
- **WHEN** 鍵盤焦點位於其他模型區內且使用者觸發收合
- **THEN** 焦點移回帶有正確 `aria-expanded` 與控制關聯的展開按鈕，收合內容退出 tab 順序；減少動態效果時不播放位移動畫

### Requirement: 自動選用主力 medium

系統 SHALL 在首次選擇及切換雲端廠商時，選取帳號可用、符合既有文字／工具能力且支援 medium 的最高優先主力模型。medium MUST 映射為 OpenAI `reasoning.effort`、Gemini `thinkingLevel`、Anthropic `output_config.effort`，不得拼接成虛構模型 ID 或直接透傳任意上游參數。使用者 SHALL 可在進階設定覆寫；同廠商重載清單時仍有效的覆寫 SHALL 被保留。

#### Scenario: 切廠商後直接送訊息
- **WHEN** 使用者切到有合格主力的廠商
- **THEN** 無需再選模型即可送訊息，實際上游請求使用顯示的模型與經驗證的 medium 設定

#### Scenario: 延遲清單不得覆蓋新選擇
- **WHEN** 使用者由廠商 A 切到 B，A 的清單較晚回來
- **THEN** A 的清單不得改動 B 的選取值或送出參數

### Requirement: 不可用與不支援設定明示

系統 MUST 拒絕不支援的模型／強度組合。沒有合格主力、空清單或載入失敗時 SHALL 明示狀態，未取得有效選取前禁止送出；有可用其他模型時 SHALL 提供手選。系統 MUST 不靜默改廠商、升推理強度或繞過風險判定與遮罩。

#### Scenario: 帳號沒有主力
- **WHEN** 清單只有可用封存模型
- **THEN** 顯示沒有合格主力，允許展開其他區手選，不自動套用未驗證的 medium

#### Scenario: 策展主力不在帳號清單
- **WHEN** 帳號模型清單不含該供應商策展主力
- **THEN** 顯示沒有合格主力，不得依名稱相近、版本較新或其他區排序自動替代

#### Scenario: 判定故障
- **WHEN** 套用預設模型後任一風險判定環節失敗
- **THEN** 請求走 LOCAL 或 BLOCK，雲端呼叫零次
