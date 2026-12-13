import "@testing-library/jest-dom/vitest";
import { vi } from "vitest";

// 模型偏好會跨掛載保存；各測試仍須從獨立的瀏覽器儲存開始。
beforeEach(() => localStorage.clear());

// provider-controls：既有測試的 fetch 替身依呼叫順序排定回應，掛載時多一次控制讀取會錯位；
// 預設以「三家啟用、搜尋開」的替身取代 hook，真實讀取與失敗即全停由 ProviderControls.test.tsx 以 vi.unmock 驗。
vi.mock("./providerControls", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./providerControls")>();
  const on = { web_search: true, providers: { openai: true, gemini: true, anthropic: true } };
  // 回傳同一物件：enabled 參照不變，才不會反覆觸發依賴它的 effect。
  const hook = { controls: on, failed: false, enabled: () => true, shownDisabled: () => false, save: async () => "" };
  return { ...actual, useProviderControls: () => hook };
});

// workspace-sidebars 決策 3：本地預設模型的讀取點會在掛載時多一次 /v1/settings，同上理由以已就緒的 qwen3:4b 替身取代；
// 真實讀取、停用與回退由 LocalModel.test.tsx 以 vi.unmock 驗。
vi.mock("./localModel", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./localModel")>();
  const ready = { model: actual.FALLBACK_LOCAL_MODEL, ready: true };
  return { ...actual, useClassifierModel: () => ready };
});

// local-model-picker：本機模型清單在掛載時多一次 /v1/local-models，同上理由以固定清單替身取代；
// 真實讀取、失敗與重新載入由 LocalModels.test.tsx 以 vi.unmock 驗。
vi.mock("./localModels", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./localModels")>();
  const list = { models: [{ id: "qwen3:1.7b", parameter_size: "2.0B" }, { id: "qwen3:4b", parameter_size: "4.0B" }], failed: false, reload: () => {} };
  return { ...actual, useLocalModels: () => list };
});
// chat-ergonomics 決策 7：會話頁的分頁記憶體跨掛載保存；各測試須從空白開始。
import { resetConversationMemory } from "./conversationMemory";
beforeEach(() => resetConversationMemory());
