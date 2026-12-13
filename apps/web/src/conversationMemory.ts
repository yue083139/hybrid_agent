// 切到其他頁再回來時沿用的會話選取與草稿：只在本分頁記憶體，不寫任何瀏覽器儲存（chat-ergonomics 決策 7）。
// 獨立成無相依模組，測試前置可重設而不提早載入元件與其 mock 對象。
export const tabMemory: { selected: string; drafts: Record<string, string> } = { selected: "", drafts: {} };
export function resetConversationMemory() { tabMemory.selected = ""; tabMemory.drafts = {}; }
