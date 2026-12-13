import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";
import { parseConnection, parseModels, type CloudProvider } from "./api";
import { streamed } from "./streamTestUtils";

const names = { gemini: "Gemini", anthropic: "Claude（Anthropic）" };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const key = "0".repeat(32);
const models = (provider: CloudProvider) => ({ provider, models: [{ id: `${provider}-synthetic`, tier: "primary", supported_reasoning_efforts: [], default_reasoning_effort: null }] });
const keys = { keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: false, last4: null, updated_at: null })) };

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    if (path.endsWith("/models")) return json(models(path.split("/")[3] as CloudProvider));
    if (path === "/v1/chat/stream") {
      const body = JSON.parse(init!.body as string) as { target: { provider: CloudProvider } };
      return streamed(json({ answer: `${body.target.provider} 合成回答`, level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "CLOUD", requested_provider: body.target.provider, sources: [] }));
    }
    if (path === "/v1/conversations") return json({ conversations: [] });
    return json(path === "/v1/settings" ? { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" } : keys);
  }));
});
afterEach(() => vi.unstubAllGlobals());

test.each(["gemini", "anthropic"] as const)("%s選型只送當則", async (provider) => {
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), provider);
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeDisabled();
  await screen.findByRole("option", { name: `${provider}-synthetic` });
  await userEvent.selectOptions(screen.getByLabelText(`${names[provider]} 模型`), `${provider}-synthetic`);
  for (const message of ["合成問題甲", "合成問題乙"]) {
    await userEvent.type(screen.getByLabelText("訊息"), message);
    await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
    expect(fetch).toHaveBeenLastCalledWith("/v1/chat/stream", expect.objectContaining({ body: JSON.stringify({ message, target: { provider, model: `${provider}-synthetic` } }) }));
  }
  expect(await screen.findAllByText(`${provider} 合成回答`)).toHaveLength(2);
  expect(Object.entries(localStorage)).toEqual([[`hybrid-agent.model.${provider}`, `${provider}-synthetic`]]);
});

test("雲端回答未完成時供應商、模型與送出均禁用", async () => {
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "gemini");
  await screen.findByRole("option", { name: "gemini-synthetic" });
  await userEvent.selectOptions(screen.getByLabelText("Gemini 模型"), "gemini-synthetic");
  let resolve!: (value: Response) => void;
  vi.mocked(fetch).mockImplementationOnce(() => new Promise((r) => { resolve = r; }));
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  expect(screen.getByLabelText("供應商")).toBeDisabled();
  expect(screen.getByLabelText("Gemini 模型")).toBeDisabled();
  expect(screen.getByRole("button", { name: "處理中…" })).toBeDisabled();
  await act(async () => resolve(await streamed(json({ answer: "合成回答", level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "CLOUD", requested_provider: "gemini", sources: [] }))));
  expect(await screen.findByText("合成回答")).toBeInTheDocument();
});

test("跨家舊清單不覆寫，切換立即清空選型", async () => {
  let resolve!: (value: Response) => void;
  await renderChat();
  vi.mocked(fetch).mockImplementationOnce(() => new Promise((r) => { resolve = r; }));
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "gemini");
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "anthropic");
  await screen.findByRole("option", { name: "anthropic-synthetic" });
  await act(async () => resolve(json(models("gemini"))));
  expect(screen.queryByRole("option", { name: "gemini-synthetic" })).not.toBeInTheDocument();
  expect(screen.getByLabelText("Claude（Anthropic） 模型")).toHaveValue("anthropic-synthetic");
});

test("錯家的模型與連線回應不能通過驗證", () => {
  expect(() => parseModels(models("gemini"), "anthropic")).toThrow();
  expect(() => parseConnection({ provider: "gemini", connected: true }, "anthropic")).toThrow();
});

test.each(["gemini", "anthropic"] as const)("%s未設金鑰可重新載入模型", async (provider) => {
  await renderChat();
  vi.mocked(fetch).mockResolvedValueOnce(json({ code: "KEY_NOT_CONFIGURED", message: key }, 409));
  await userEvent.selectOptions(screen.getByLabelText("供應商"), provider);
  expect(await screen.findByRole("alert")).toHaveTextContent("尚未設定金鑰");
  expect(document.body.innerHTML).not.toContain(key);
  await userEvent.click(screen.getByRole("button", { name: "重新載入模型" }));
  expect(await screen.findByRole("option", { name: `${provider}-synthetic` })).toBeInTheDocument();
});

test.each(["gemini", "anthropic"] as const)("%s金鑰清空與空body連線測試", async (provider) => {
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  const group = await screen.findByRole("group", { name: names[provider] });
  const input = within(group).getByLabelText(`${names[provider]} API 金鑰`);
  vi.mocked(fetch).mockResolvedValueOnce(json({ provider, configured: true, last4: "0000", updated_at: null }));
  await userEvent.type(input, key);
  await userEvent.click(within(group).getByRole("button", { name: "儲存金鑰" }));
  await within(group).findByText("已設定・末四碼 0000");
  expect(input).toHaveValue("");
  vi.mocked(fetch).mockResolvedValueOnce(json({ provider, connected: true }));
  await userEvent.click(within(group).getByRole("button", { name: "測試連線" }));
  expect(await within(group).findByText(`${names[provider]} 連線成功`)).toBeInTheDocument();
  expect(fetch).toHaveBeenLastCalledWith(`/v1/providers/${provider}/test`, expect.objectContaining({ method: "POST" }));
  expect(vi.mocked(fetch).mock.calls.at(-1)![1]?.body).toBeUndefined();
});

test("離開設定頁後舊連線不影響新的金鑰表單", async () => {
  vi.mocked(fetch).mockImplementation(async (path) => json(path === "/v1/settings" ? { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" } : { keys: keys.keys.map((k) => ({ ...k, configured: true, last4: "0000" })) }));
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  let resolve!: (value: Response) => void;
  const group = await screen.findByRole("group", { name: "Gemini" });
  vi.mocked(fetch).mockImplementationOnce(() => new Promise((r) => { resolve = r; }));
  await userEvent.click(within(group).getByRole("button", { name: "測試連線" }));
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  await screen.findByRole("group", { name: "Gemini" });
  await act(async () => resolve(json({ provider: "gemini", connected: true })));
  expect(screen.queryByText("Gemini 連線成功")).not.toBeInTheDocument();
});
