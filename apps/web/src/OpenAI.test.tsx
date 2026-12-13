import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";
import { streamed } from "./streamTestUtils";

const key = "sk-" + "0".repeat(32);
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const models = { provider: "openai", models: [{ id: "synthetic-model", tier: "primary", supported_reasoning_efforts: [], default_reasoning_effort: null }] };
const keys = { keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: false, last4: null, updated_at: null })) };
const answer = { answer: "OpenAI 合成回答", level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "CLOUD", requested_provider: "openai", sources: [] };

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (path: string) => path === "/v1/chat/stream" ? streamed(json(answer)) : json(path.endsWith("/models") ? models : path === "/v1/conversations" ? { conversations: [] } : path === "/v1/settings" ? { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" } : keys)));
});
afterEach(() => vi.unstubAllGlobals());

test("選OpenAI動態模型，只送當則訊息並呈現回答", async () => {
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  const selection = await screen.findByLabelText("OpenAI 模型");
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeDisabled();
  await userEvent.selectOptions(selection, "synthetic-model");
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題甲");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  expect(await screen.findByText(answer.answer)).toBeInTheDocument();
  expect(fetch).toHaveBeenLastCalledWith("/v1/chat/stream", expect.objectContaining({ body: JSON.stringify({ message: "合成問題甲", target: { provider: "openai", model: "synthetic-model" } }) }));
  expect(Object.entries(localStorage)).toEqual([["hybrid-agent.model.openai", "synthetic-model"]]);
});

test("未設金鑰提示設定並可重新載入清單", async () => {
  await renderChat();
  vi.mocked(fetch).mockResolvedValueOnce(json({ code: "KEY_NOT_CONFIGURED", message: key }, 409));
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  expect(await screen.findByRole("alert")).toHaveTextContent("尚未設定金鑰");
  expect(document.body.innerHTML).not.toContain(key);
  await userEvent.click(screen.getByRole("button", { name: "重新載入模型" }));
  expect(await screen.findByRole("option", { name: "synthetic-model" })).toBeInTheDocument();
});

test("切回本地後舊模型清單不覆寫", async () => {
  let resolve!: (value: Response) => void;
  await renderChat();
  vi.mocked(fetch).mockImplementationOnce(() => new Promise((r) => { resolve = r; }));
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "ollama");
  await act(async () => resolve(json(models)));
  expect(screen.getByLabelText("模型 ID")).toHaveValue("qwen3:4b");
  expect(screen.queryByLabelText("OpenAI 模型")).not.toBeInTheDocument();
});

test("OpenAI連線測試只送空POST，不攜金鑰或對話", async () => {
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  const group = await screen.findByRole("group", { name: "OpenAI" });
  const input = within(group).getByLabelText("OpenAI API 金鑰");
  vi.mocked(fetch).mockResolvedValueOnce(json({ provider: "openai", configured: true, last4: "0000", updated_at: null }));
  await userEvent.type(input, key);
  await userEvent.click(within(group).getByRole("button", { name: "儲存金鑰" }));
  await within(group).findByText("已設定・末四碼 0000");
  vi.mocked(fetch).mockResolvedValueOnce(json({ provider: "openai", connected: true }));
  await userEvent.click(within(group).getByRole("button", { name: "測試連線" }));
  expect(await within(group).findByText("OpenAI 連線成功")).toBeInTheDocument();
  expect(fetch).toHaveBeenLastCalledWith("/v1/providers/openai/test", expect.objectContaining({ method: "POST" }));
  const init = vi.mocked(fetch).mock.calls.at(-1)![1];
  expect(init?.body).toBeUndefined();
  expect(input).toHaveValue("");
});
