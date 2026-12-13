import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderChat } from "./renderChat";
import Conversations from "./Conversations";
import SettingsPage from "./SettingsPage";

// test-setup 預設以全啟用替身取代 hook；本檔驗真實讀取。
vi.unmock("./providerControls");

// provider-controls M-159：停用者不可選、送出與重送停用、不自動改選、不打停用者模型清單、讀取失敗視為全停。
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const controls = (disabled: string[] = [], web_search = true) => ({ web_search, providers: Object.fromEntries(["openai", "gemini", "anthropic"].map((p) => [p, !disabled.includes(p)])) });
const models = (provider: string) => ({ provider, models: [{ id: `${provider}-m`, tier: "primary", supported_reasoning_efforts: [], default_reasoning_effort: null }] });
const keys = { keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: true, last4: "0000", updated_at: null })) };
const turn = (provider: string) => ({
  request_id: "00000000-0000-4000-8000-000000000001", message: "合成問題", marks: [], revised_marks: null,
  target: { provider, model: `${provider}-m`, reasoning_effort: null }, status: "completed",
  result: { answer: null, level: "HIGH_RISK", categories: ["COMPANY_CONFIDENTIAL"], spans: [], highlights: [], reason_code: "MODEL_FLAGGED", route: "BLOCK", requested_provider: provider, sources: [], thinking: null },
  context: { included_turns: 0, omitted_turns: 0, input_characters: 4 }, error_code: null, created_at: "2026-12-09T00:00:00Z",
});
const conversation = (provider: string) => ({ id: "11111111-1111-4111-8111-111111111111", title: "合成會話", target: { provider, model: `${provider}-m`, reasoning_effort: null }, revision: 1, created_at: "2026-12-09T00:00:00Z", updated_at: "2026-12-09T00:00:00Z", pending_request_id: null, turns: [turn(provider)] });

function stub(reply: () => Response | Promise<Response>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/v1/provider-controls" && init?.method === "PUT") return json(JSON.parse(String(init.body)));
    if (url === "/v1/provider-controls") return reply();
    const match = /^\/v1\/providers\/(\w+)\/models$/.exec(url);
    if (match) return json(models(match[1]));
    if (url === "/v1/conversations") { const row: Record<string, unknown> = { ...conversation("gemini") }; delete row.turns; return json({ conversations: [row] }); }
    if (url.startsWith("/v1/conversations/")) return json(conversation("gemini"));
    if (url === "/v1/settings") return json({ high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" });
    if (url === "/v1/rules") return json({ rules: [] });
    if (url === "/v1/conversations/retention") return json({ retention_days: null, revision: 0, last_sweep: { status: "never", at: null, deleted: 0, compacted: false } });
    return json(keys);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
afterEach(() => vi.unstubAllGlobals());
const urls = (fetchMock: ReturnType<typeof stub>) => fetchMock.mock.calls.map(([url]) => url);

test("停用者在對話選單不可選並標示，其餘可選", async () => {
  stub(() => json(controls(["gemini"])));
  await renderChat();
  const option = await screen.findByRole("option", { name: "Gemini（雲端）（已停用）" });
  expect(option).toBeDisabled();
  expect(screen.getByRole("option", { name: "OpenAI（雲端）" })).toBeEnabled();
});

test("控制載入前已選的供應商：載入前不請求模型清單，載入後為停用則提示且不可送出", async () => {
  let release!: (r: Response) => void;
  const fetchMock = stub(() => new Promise<Response>((r) => { release = r; }));
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "gemini");
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題");
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeDisabled();
  expect(urls(fetchMock)).not.toContain("/v1/providers/gemini/models");
  release(json(controls(["gemini"])));
  expect(await screen.findByText("此供應商已停用，請改選或到設定頁啟用")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeDisabled();
  expect(urls(fetchMock)).not.toContain("/v1/providers/gemini/models");
  expect(urls(fetchMock)).not.toContain("/v1/chat/stream");
});

test("讀取控制失敗時三家皆不可選並提示雲端暫停", async () => {
  const fetchMock = stub(() => json({ code: "PROVIDER_CONTROLS_UNAVAILABLE" }, 503));
  await renderChat();
  expect(await screen.findByText("無法讀取供應商設定，雲端暫停")).toBeInTheDocument();
  for (const name of ["OpenAI", "Gemini", "Claude（Anthropic）"]) expect(screen.getByRole("option", { name: `${name}（雲端）（已停用）` })).toBeDisabled();
  expect(urls(fetchMock).some((url) => url.endsWith("/models"))).toBe(false);
});

test("回應多一鍵視為讀取失敗", async () => {
  stub(() => json({ ...controls(), extra: true }));
  await renderChat();
  expect(await screen.findByText("無法讀取供應商設定，雲端暫停")).toBeInTheDocument();
});

test("會話目標為停用者：送出與歷史輪重送皆停用、提示，且不請求其模型清單或聊天", async () => {
  const fetchMock = stub(() => json(controls(["gemini"])));
  render(<Conversations />);
  expect((await screen.findAllByText("此供應商已停用，請改選或到設定頁啟用")).length).toBeGreaterThan(0);
  await userEvent.type(screen.getByLabelText("會話訊息"), "合成新問題");
  expect(screen.getByRole("button", { name: "送出會話訊息" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "編輯風險" }));
  expect(screen.getByRole("button", { name: "自動替換為占位符後送出" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "原文照送（憑證仍遮罩）" })).toBeDisabled();
  expect(screen.getByRole("option", { name: "Gemini（已停用）" })).toBeDisabled();
  await waitFor(() => expect(urls(fetchMock)).toContain("/v1/provider-controls"));
  expect(urls(fetchMock).some((url) => url === "/v1/providers/gemini/models" || url.endsWith("/chat/stream"))).toBe(false);
  // 不自動改選：會話供應商仍顯示 gemini。
  expect((screen.getByLabelText("會話供應商") as HTMLSelectElement).value).toBe("gemini");
});

test("設定頁可停用供應商與關搜尋，送出完整本體", async () => {
  const fetchMock = stub(() => json(controls()));
  render(<SettingsPage />);
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  const section = within(await screen.findByRole("region", { name: "雲端供應商" }));
  await userEvent.click(await section.findByRole("checkbox", { name: "OpenAI" }));
  await waitFor(() => expect(section.getByRole("checkbox", { name: "OpenAI" })).not.toBeChecked());
  await userEvent.click(section.getByRole("checkbox", { name: "連網搜尋" }));
  const puts = fetchMock.mock.calls.filter(([url, init]) => url === "/v1/provider-controls" && init?.method === "PUT").map(([, init]) => JSON.parse(String(init!.body)));
  expect(puts).toEqual([controls(["openai"]), controls(["openai"], false)]);
});
