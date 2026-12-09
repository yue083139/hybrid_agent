import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import SettingsPage from "./SettingsPage";

// settings-risk-action D7：設定頁可改高危處置，以伺服器回應為準。
const keys = { keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: false, last4: null, updated_at: null })) };
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const settings = (action: string, source: string) => ({ high_risk_action: action, high_risk_action_source: source, classifier_model: "qwen3:4b" });

function stub(initial: object, patchReply?: Response) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/v1/settings" && init?.method === "PATCH") return patchReply ?? response(settings(JSON.parse(String(init.body)).high_risk_action, "RUNTIME"));
    if (url === "/v1/settings") return response(initial);
    if (url === "/v1/rules") return response({ rules: [] });
    // history-data-controls 的資料控制區塊；給合法回應，避免額外警示干擾本檔斷言。
    // custom-instructions 區塊；未設定是正常狀態，不產生警示。
    if (url === "/v1/custom-instructions") return response({ code: "INSTRUCTIONS_NOT_SET" }, 404);
    if (url === "/v1/conversations/retention") return response({ retention_days: null, revision: 0, last_sweep: { status: "never", at: null, deleted: 0, compacted: false } });
    return response(keys);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
afterEach(() => vi.unstubAllGlobals());

async function panel() {
  return within(await screen.findByRole("group", { name: "高危內容選雲端模型時" }));
}

test("可二選一儲存，送出本體只含 high_risk_action，畫面以回應為準", async () => {
  const fetchMock = stub(settings("LOCAL", "DEFAULT"));
  render(<SettingsPage />);
  const g = await panel();
  expect(g.getByRole("radio", { name: "改由本機模型回答" })).toBeChecked();
  await userEvent.click(g.getByRole("radio", { name: "拒絕，不回答" }));
  await userEvent.click(screen.getByRole("button", { name: "儲存高危處置" }));
  const call = fetchMock.mock.calls.find(([url, init]) => url === "/v1/settings" && init?.method === "PATCH")!;
  expect(JSON.parse(String(call[1]!.body))).toEqual({ high_risk_action: "BLOCK" });
  expect((call[1]!.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  expect(await screen.findByText("已儲存")).toBeInTheDocument();
  expect(g.getByRole("radio", { name: "拒絕，不回答" })).toBeChecked();
  expect(screen.getByText("qwen3:4b", { exact: true })).toBeInTheDocument();
});

test("環境變數鎖定時停用並說明", async () => {
  stub(settings("BLOCK", "ENV"));
  render(<SettingsPage />);
  const g = await panel();
  expect(g.getByRole("radio", { name: "改由本機模型回答" })).toBeDisabled();
  expect(g.getByRole("radio", { name: "拒絕，不回答" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "儲存高危處置" })).toBeDisabled();
  expect(screen.getByText(/HYBRID_HIGH_RISK_ACTION/)).toBeInTheDocument();
});

test("FALLBACK 顯示合併警示，儲存回 503 改顯示資料目錄訊息且選取回到伺服器值", async () => {
  stub(settings("BLOCK", "FALLBACK"), response({ code: "SETTINGS_UNAVAILABLE" }, 503));
  render(<SettingsPage />);
  const g = await panel();
  expect(screen.getByRole("alert")).toHaveTextContent("設定無法讀取，暫以『拒絕』處理；請重新儲存，若儲存失敗請檢查資料目錄後重啟");
  await userEvent.click(g.getByRole("radio", { name: "改由本機模型回答" }));
  await userEvent.click(screen.getByRole("button", { name: "儲存高危處置" }));
  expect(await screen.findByText("資料目錄無法存取，請檢查後重啟")).toBeInTheDocument();
  expect(g.getByRole("radio", { name: "拒絕，不回答" })).toBeChecked();
});

test("儲存回 409 顯示鎖定訊息，選取回到伺服器值", async () => {
  stub(settings("LOCAL", "RUNTIME"), response({ code: "SETTING_LOCKED" }, 409));
  render(<SettingsPage />);
  const g = await panel();
  await userEvent.click(g.getByRole("radio", { name: "拒絕，不回答" }));
  await userEvent.click(screen.getByRole("button", { name: "儲存高危處置" }));
  expect(await screen.findByText(/由環境變數 HYBRID_HIGH_RISK_ACTION 鎖定/)).toBeInTheDocument();
  expect(g.getByRole("radio", { name: "改由本機模型回答" })).toBeChecked();
});

test("設定值不寫入瀏覽器儲存", async () => {
  stub(settings("LOCAL", "DEFAULT"));
  const setItem = vi.spyOn(Storage.prototype, "setItem");
  render(<SettingsPage />);
  const g = await panel();
  await userEvent.click(g.getByRole("radio", { name: "拒絕，不回答" }));
  await userEvent.click(screen.getByRole("button", { name: "儲存高危處置" }));
  await screen.findByText("已儲存");
  expect(setItem.mock.calls.some(([, value]) => String(value).includes("BLOCK"))).toBe(false);
  setItem.mockRestore();
});
