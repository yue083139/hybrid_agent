import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { parseDeviceFit } from "./api";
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
    // device-fit-classifier 本機模型區；給合法回應，避免額外警示干擾本檔斷言。
    if (url === "/v1/device-fit") return response({ vram_budget_ratio: 0.4, source: "DEFAULT" });
    // answer-language 回答語言區；給合法回應，避免額外警示干擾本檔斷言。
    if (url === "/v1/answer-language") return response({ language: "NONE", source: "DEFAULT" });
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

// device-fit-classifier D6：本機模型區，畫面以伺服器回應為準。
const fit = (ratio: number, source = "RUNTIME") => ({ vram_budget_ratio: ratio, source });

function stubFit(initial: unknown, putReply?: Response) {
  const base = stub(settings("LOCAL", "DEFAULT"));
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/v1/device-fit" && init?.method === "PUT") return putReply ?? response(fit(JSON.parse(String(init.body)).vram_budget_ratio));
    if (url === "/v1/device-fit") return response(initial);
    return base(url, init);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function fitPanel() {
  await userEvent.click(screen.getByRole("button", { name: "模型" }));
  return within(await screen.findByRole("region", { name: "本機模型" }));
}

test("本機模型區顯示分類模型與伺服器比例", async () => {
  stubFit(fit(0.4, "DEFAULT"));
  render(<SettingsPage />);
  const p = await fitPanel();
  expect(await p.findByText("qwen3:4b", { exact: true })).toBeInTheDocument();
  const slider = await p.findByRole("slider", { name: "顯卡預算比例" });
  expect(slider).toHaveValue("40");
  expect(slider).toHaveAttribute("min", "10");
  expect(slider).toHaveAttribute("max", "90");
  expect(slider).toHaveAttribute("step", "5");
});

test("調到 50% 儲存成功顯示生效提示，送出本體只含 vram_budget_ratio", async () => {
  const fetchMock = stubFit(fit(0.4, "DEFAULT"));
  render(<SettingsPage />);
  const p = await fitPanel();
  const slider = await p.findByRole("slider", { name: "顯卡預算比例" });
  fireEvent.change(slider, { target: { value: "50" } });
  await userEvent.click(p.getByRole("button", { name: "儲存顯卡預算比例" }));
  const call = fetchMock.mock.calls.find(([url, init]) => url === "/v1/device-fit" && init?.method === "PUT")!;
  expect(JSON.parse(String(call[1]!.body))).toEqual({ vram_budget_ratio: 0.5 });
  expect((call[1]!.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  expect(await p.findByText("下次 make dev 起服務時生效")).toBeInTheDocument();
  expect(p.getByText("50%")).toBeInTheDocument();
  expect(slider).toHaveValue("50");
});

test("畫面以伺服器回應為準：回應值與送出值不同時顯示回應值", async () => {
  stubFit(fit(0.4, "DEFAULT"), response(fit(0.45)));
  render(<SettingsPage />);
  const p = await fitPanel();
  const slider = await p.findByRole("slider", { name: "顯卡預算比例" });
  fireEvent.change(slider, { target: { value: "50" } });
  await userEvent.click(p.getByRole("button", { name: "儲存顯卡預算比例" }));
  await p.findByText("下次 make dev 起服務時生效");
  expect(slider).toHaveValue("45");
});

test("儲存失敗回到伺服器值並顯示錯誤", async () => {
  stubFit(fit(0.6), response({ code: "SETTINGS_UNAVAILABLE" }, 503));
  render(<SettingsPage />);
  const p = await fitPanel();
  const slider = await p.findByRole("slider", { name: "顯卡預算比例" });
  await waitFor(() => expect(slider).toHaveValue("60"));
  fireEvent.change(slider, { target: { value: "30" } });
  await userEvent.click(p.getByRole("button", { name: "儲存顯卡預算比例" }));
  expect(await p.findByText("資料目錄無法存取，請檢查後重啟")).toBeInTheDocument();
  expect(slider).toHaveValue("60");
  expect(p.queryByText("下次 make dev 起服務時生效")).toBeNull();
});

test("回應不符契約視為失敗，回到伺服器值", async () => {
  stubFit(fit(0.6), response({ vram_budget_ratio: 0.95, source: "RUNTIME" }));
  render(<SettingsPage />);
  const p = await fitPanel();
  const slider = await p.findByRole("slider", { name: "顯卡預算比例" });
  await waitFor(() => expect(slider).toHaveValue("60"));
  fireEvent.change(slider, { target: { value: "30" } });
  await userEvent.click(p.getByRole("button", { name: "儲存顯卡預算比例" }));
  expect(await p.findByText("回應格式不符契約，請稍後重試")).toBeInTheDocument();
  expect(slider).toHaveValue("60");
});

test("FALLBACK 顯示以 40% 生效的說明", async () => {
  stubFit(fit(0.4, "FALLBACK"));
  render(<SettingsPage />);
  const p = await fitPanel();
  expect(await p.findByText(/設定檔無法讀取，暫以 40% 推薦/)).toBeInTheDocument();
});

test("parseDeviceFit 嚴格驗證", () => {
  expect(parseDeviceFit(fit(0.6))).toEqual({ vram_budget_ratio: 0.6, source: "RUNTIME" });
  expect(parseDeviceFit(fit(0.15, "DEFAULT"))).toEqual({ vram_budget_ratio: 0.15, source: "DEFAULT" });
  for (const bad of [fit(0.95), fit(0.05), fit(0.33), fit(0.6, "ENV"), { vram_budget_ratio: 0.6 }, { ...fit(0.6), extra: 1 }, { vram_budget_ratio: "0.6", source: "RUNTIME" }, null, []]) {
    expect(() => parseDeviceFit(bad)).toThrow();
  }
});

// workspace-sidebars 決策 1（M-180）：左側五類分類欄，一次只顯示一類；非目前分類以 hidden 保留掛載。
const LAYOUT: [string, string[]][] = [
  ["風險與出境", ["風險處置", "出境名單"]],
  ["模型", ["本機模型", "回答語言", "自訂指示"]],
  ["雲端", ["雲端供應商", "供應商金鑰"]],
  ["介面", ["介面", "顯示"]],
  ["資料", ["資料控制"]],
];

test("五類分類欄預設第一類，切換後只顯示該類，十個既有區塊各屬一類（M-180）", async () => {
  stub(settings("LOCAL", "DEFAULT"));
  const { container } = render(<SettingsPage />);
  const nav = screen.getByRole("navigation", { name: "設定分類" });
  expect(within(nav).getAllByRole("button").map((b) => b.textContent)).toEqual(LAYOUT.map(([name]) => name));
  expect(within(nav).getByRole("button", { name: "風險與出境" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))).toEqual(LAYOUT[0][1]);
  for (const [name, regions] of LAYOUT) {
    await userEvent.click(within(nav).getByRole("button", { name }));
    expect(within(nav).getByRole("button", { name })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))).toEqual(regions);
  }
  // 所有分類加總恰為 10 個頂層區塊（answer-language 加回答語言）、無重複，且每個都包在分組面板內。
  const all = [...container.querySelectorAll("section[aria-label]")].map((s) => s.getAttribute("aria-label"));
  expect(all).toHaveLength(10);
  expect(new Set(all).size).toBe(10);
  expect([...all].sort()).toEqual(LAYOUT.flatMap(([, regions]) => regions).sort());
  for (const section of container.querySelectorAll("section[aria-label]")) expect(section).toHaveClass("settings-group");
});

test("切換分類後未儲存的金鑰輸入仍保留（M-180）", async () => {
  stub(settings("LOCAL", "DEFAULT"));
  render(<SettingsPage />);
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  const input = await screen.findByLabelText("OpenAI API 金鑰");
  await userEvent.type(input, "未送出的合成輸入");
  await userEvent.click(screen.getByRole("button", { name: "介面" }));
  expect(screen.queryByRole("group", { name: "OpenAI" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  expect(screen.getByLabelText("OpenAI API 金鑰")).toHaveValue("未送出的合成輸入");
});

// workspace-sidebars 決策 6（M-185）：開關保留語意。
test("「本地思考預設展開」以 checkbox 角色取得並可切換偏好（M-185）", async () => {
  stub(settings("LOCAL", "DEFAULT"));
  render(<SettingsPage />);
  expect((await screen.findByRole("radio", { name: "改由本機模型回答" })).closest(".segmented")).not.toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "介面" }));
  const toggle = screen.getByRole("checkbox", { name: "本地思考預設展開" });
  expect(toggle.closest("label")).toHaveClass("switch");
  expect(toggle).not.toBeChecked();
  toggle.focus();
  await userEvent.keyboard(" ");
  expect(toggle).toBeChecked();
  expect(JSON.parse(localStorage.getItem("hybrid-agent.ui-preferences")!).thinkingOpen).toBe(true);
});
