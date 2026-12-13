## ADDED Requirements

### Requirement: 鍵盤快捷鍵

介面 MUST 提供新增會話、聚焦會話搜尋、聚焦輸入框與開關說明面板的快捷鍵；輸入法組字中 MUST NOT 觸發任何快捷鍵；焦點在輸入元件內時 `/` MUST 照常輸入。

#### Scenario: 組字中不觸發
- **WHEN** 使用者以注音選字時按下 Ctrl＋/
- **THEN** 說明面板 MUST NOT 開啟

#### Scenario: 開關說明面板
- **WHEN** 使用者按 Ctrl＋/ 後再按 Esc
- **THEN** 說明面板 MUST 先開啟後關閉

### Requirement: 等待進度與窄螢幕會話欄

等待回覆時 MUST 顯示經過秒數；視窗寬度不超過 700px 時，選取會話後會話欄 MUST 收起；改名與刪除確認 MUST 可用 Esc 取消。

#### Scenario: 窄螢幕選會話
- **WHEN** 視窗寬 700px 以下且使用者點選某會話
- **THEN** 會話欄 MUST 收起
