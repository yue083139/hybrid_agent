# 持久會話規格 delta v0.3（override-three-choices）

## MODIFIED Requirements

### Requirement: 歷史上下文安全

每次使用歷史上下文時，系統 MUST 在本機重新判定送出範圍內的全部使用者及助手訊息；敏感內容 MUST 遮罩後才出境。任一內容高危或判定環節故障 MUST 使整次請求走 LOCAL 或 BLOCK、雲端呼叫零次，唯一例外是當則附 human-exposure-review 定義的有效人工覆寫，此時路由為 `LOCAL` 或 `BLOCK` 的歷史輪次 MUST 整輪移出上下文，其餘每一列與整體 MUST 依覆寫的 `mode` 以確定性資料與第一輪判定已得的標示重算遮罩後才出境，MUST NOT 再呼叫本地模型：`RAW` 時每一列只遮憑證；`MASK_ALL` 時每一列遮該列全部 `BLOCK` 標示、黃色、個資與憑證，整體判定的 `BLOCK` 標示所交疊的列 MUST 整列遮罩。重算 MUST 只使用首判已選定的列並移除未出境輪次的列，MUST NOT 重新選取上下文視窗；各列標示 MUST 以輪次識別鍵對應，不得以排除後的位置對應；對應或映射失敗 MUST 維持高危、雲端呼叫零次。首判中任一歷史列帶 `kind=BLOCK` 標示時，當則標示 MUST 含一筆整則範圍、`source=HISTORY` 的 `BLOCK` 項目，不論當則等級。取歷史、改名及切會話 MUST 不觸發額外雲端內容請求。

#### Scenario: 先前答案含還原後個資
- **WHEN** 新一輪引用含敏感原文的歷史回答
- **THEN** 雲端收到重新遮罩後上下文，未收到敏感原文，回應僅在本機還原

#### Scenario: 歷史判定故障或高危
- **WHEN** 任一歷史訊息判定失敗或為高危，且當則未附有效人工覆寫
- **THEN** 整次請求不得送雲端，雲端轉接器呼叫零次

#### Scenario: 覆寫不帶出先前被擋的輪次
- **WHEN** 第一輪判高危並由本地回答，第二輪附有效人工覆寫（任一 `mode`）
- **THEN** 雲端收到的上下文 MUST NOT 含第一輪的使用者訊息與本地回答

#### Scenario: 自動替換遮住歷史列的模型標示
- **WHEN** 歷史使用者列在第一輪判定中被本地模型判高危，當則附有效人工覆寫（`mode=MASK_ALL`）
- **THEN** 雲端收到的上下文 MUST NOT 含該列原文

#### Scenario: 超過視窗且有未出境輪次時覆寫
- **WHEN** 會話已有 10 輪、第 10 輪路由為 `LOCAL`，某歷史列被本地模型判高危，當則附有效人工覆寫（`mode=MASK_ALL`）
- **THEN** 覆寫 MUST 成功出境一次，雲端上下文 MUST NOT 含首判視窗外的第 2 輪與第 10 輪，被判高危的那一列 MUST 只以占位符出現

#### Scenario: 當則與歷史同為高危時仍提示歷史
- **WHEN** 歷史列含 deny 名單字，當則也被使用者標紅
- **THEN** 當則標示 MUST 含 `source=HISTORY` 項目

#### Scenario: 原文照送時歷史紅色以原文出境、憑證仍遮
- **WHEN** 歷史輪含 deny 名單字與一把合成金鑰，當則附有效人工覆寫（`mode=RAW`）與確認詞
- **THEN** 雲端收到的上下文 MUST 含該 deny 名單字，MUST NOT 含該金鑰

### Requirement: 逐則標記隨輪次持久化

使用者訊息附帶的 `marks` MUST 隨該輪次加密保存（只存位置與動作，不另存原文副本），並 MUST 在之後每次以該輪作為歷史上下文重判時重新套用；該輪 `revised_marks` 非 null 時 MUST 以其取代 `marks`，重新套用與字面值傳播皆同。本會話全部已完成輪次（不限於進入上下文者）的 `MASK` 與 `BLOCK` 標記所標範圍的原文字面值，MUST 在該次上下文的每一列（含助手回答列）以相同動作比對；`ALLOW` 標記 MUST 只作用於原列原範圍。輪次結果的 `highlights` MUST 隨輪次保存，供重新載入時顯示。

#### Scenario: 上一輪標黃的片段
- **WHEN** 第一輪把「王小明」標為 `MASK` 後送出，第二輪的歷史上下文納入第一輪
- **THEN** 第二輪雲端收到的上下文 MUST NOT 含「王小明」

#### Scenario: 雲端回答引用了標黃片段
- **WHEN** 第一輪把「王小明」標為 `MASK`，雲端回答引用其占位符並在本機還原為「王小明」後保存，第二輪的歷史上下文納入第一輪的使用者與助手列
- **THEN** 第二輪雲端收到的上下文 MUST NOT 含「王小明」

#### Scenario: 標記輪次已滑出上下文窗口
- **WHEN** 第一輪把「王小明」標為 `MASK`，第二輪雲端回答引用並在本機還原為「王小明」，第十輪的上下文只含第二至第九輪
- **THEN** 第十輪雲端收到的上下文 MUST NOT 含「王小明」

#### Scenario: 上一輪標紅的片段
- **WHEN** 第一輪把某片段標為 `BLOCK`（因而走本地），第二輪的歷史上下文納入第一輪
- **THEN** 第二輪最終等級 MUST 為 `HIGH_RISK`，除非第二輪附有效人工覆寫

#### Scenario: 事後修改取代原標記
- **WHEN** 第一輪送出時把「王小明」標為 `MASK`，事後經已完成輪次標記端點改為空陣列（`revised_marks` 為 `[]`），第二輪的歷史上下文納入第一輪
- **THEN** 第二輪的重判 MUST NOT 套用第一輪原 `marks` 中的 `MASK`

## ADDED Requirements

### Requirement: 已完成輪次的標記可事後修改

使用者 MAY 修改已完成輪次的逐則標記；系統 MUST 以該輪原訊息驗證標記（越界、顛倒、重疊回 422）、受 `expected_revision` 保護，且 MUST 只寫入該輪的 `revised_marks`、MUST NOT 修改 `marks` 與該輪結果、MUST NOT 觸發任何判定或雲端呼叫。上下文的列標記與傳播 MUST 以 `revised_marks`（非 null 時）取代 `marks`，自下一次請求起生效；已出境的內容不收回。冪等比對 MUST 只看原 `marks`。未完成輪次 MUST 回 409；會話有保留中請求時 MUST 回 409 `CONVERSATION_BUSY`。

#### Scenario: 事後修改不破壞冪等
- **WHEN** 已完成輪次經事後修改標記後，用戶端以同 `request_id` 與原 `marks` 重送
- **THEN** MUST 回原輪次、MUST NOT 回 `REQUEST_CONFLICT`，雲端呼叫次數 MUST 為 0

#### Scenario: 事後標黃影響下一輪
- **WHEN** 第一輪含「王小明」並已送雲端，使用者事後把該輪的「王小明」標為 `MASK`，再送第二輪
- **THEN** 修改請求本身雲端呼叫次數 MUST 為 0，第二輪雲端收到的上下文 MUST NOT 含「王小明」
