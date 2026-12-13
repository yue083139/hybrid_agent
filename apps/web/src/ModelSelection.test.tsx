import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderChat } from "./renderChat";
import { streamed } from "./streamTestUtils";

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
const list = (provider: string) => ({ provider, models: [
  { id: `${provider}-primary`, tier: "primary", supported_reasoning_efforts: ["medium"], default_reasoning_effort: "medium" },
  { id: `${provider}-other`, tier: "other", supported_reasoning_efforts: [], default_reasoning_effort: null },
] });

beforeEach(() => { localStorage.clear(); vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
  if (path.endsWith("/models")) return json(list(path.split("/")[3]));
  if (path === "/v1/chat/stream") return streamed(json({ answer: "合成回答", level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "CLOUD", requested_provider: JSON.parse(init!.body as string).target.provider, sources: [] }));
  if (path === "/v1/conversations") return json({ conversations: [] });
  return json({ keys: [] });
})); });
afterEach(() => { localStorage.clear(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

test("主力自動選 medium，其他模型預設收合並可由鍵盤展開", async () => {
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  expect(await screen.findByLabelText("OpenAI 模型")).toHaveValue("openai-primary");
  const toggle = screen.getByRole("button", { name: "其他模型（封存）" });
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  expect(screen.queryByRole("option", { name: "openai-other" })).not.toBeInTheDocument();
  await userEvent.click(toggle);
  expect(toggle).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByRole("option", { name: "openai-other" })).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  expect(fetch).toHaveBeenLastCalledWith("/v1/chat/stream", expect.objectContaining({ body: JSON.stringify({ message: "合成問題", target: { provider: "openai", model: "openai-primary", reasoning_effort: "medium" } }) }));
});

test("舊廠商延遲清單不得覆蓋新廠商主力", async () => {
  let resolve!: (response: Response) => void;
  await renderChat();
  vi.mocked(fetch).mockImplementationOnce(() => new Promise((done) => { resolve = done; }));
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "gemini");
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "anthropic");
  expect(await screen.findByLabelText("Claude（Anthropic） 模型")).toHaveValue("anthropic-primary");
  await act(async () => resolve(json(list("gemini"))));
  expect(screen.getByLabelText("Claude（Anthropic） 模型")).toHaveValue("anthropic-primary");
});

test("只有封存模型時不自動套 medium 且禁止送出", async () => {
  await renderChat();
  vi.mocked(fetch).mockResolvedValueOnce(json({ provider: "openai", models: [list("openai").models[1]] }));
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  expect(await screen.findByText("沒有合格主力模型")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeDisabled();
});

test("重載期間不得以舊選項省略 medium 送出", async () => {
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  const modelSelect = await screen.findByLabelText("OpenAI 模型");
  expect(modelSelect).toHaveValue("openai-primary");
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題");
  let resolve!: (response: Response) => void;
  vi.mocked(fetch).mockImplementationOnce(() => new Promise((done) => { resolve = done; }));
  await userEvent.click(screen.getByRole("button", { name: "重新載入模型" }));
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeDisabled();
  expect(fetch).not.toHaveBeenCalledWith("/v1/chat/stream", expect.anything());
  await act(async () => resolve(json(list("openai"))));
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeEnabled();
});


test("手選模型跨重新掛載與廠商切換保留，只保存模型 ID", async () => {
  const view = await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  await screen.findByRole("option", { name: "openai-primary" });
  await userEvent.click(screen.getByRole("button", { name: "其他模型（封存）" }));
  await userEvent.selectOptions(screen.getByLabelText("其他模型選擇"), "openai-other");
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題");
  expect(localStorage.getItem("hybrid-agent.model.openai")).toBe("openai-other");
  expect(localStorage.length).toBe(1);
  view.unmount();
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  expect(await screen.findByRole("option", { name: "openai-other" })).toBeInTheDocument();
  expect(screen.getByLabelText("OpenAI 模型")).toHaveValue("openai-other");
  expect(screen.getByLabelText("訊息")).toHaveValue("");
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "gemini");
  expect(await screen.findByRole("option", { name: "gemini-primary" })).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  expect(await screen.findByRole("option", { name: "openai-other" })).toBeInTheDocument();
  expect(screen.getByLabelText("OpenAI 模型")).toHaveValue("openai-other");
});

test("保存模型失效時允許主力回退並送出 medium", async () => {
  localStorage.setItem("hybrid-agent.model.openai", "openai-missing");
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  await screen.findByRole("option", { name: "openai-primary" });
  expect(screen.getByLabelText("OpenAI 模型")).toHaveValue("openai-primary");
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  expect(fetch).toHaveBeenLastCalledWith("/v1/chat/stream", expect.objectContaining({ body: JSON.stringify({ message: "合成問題", target: { provider: "openai", model: "openai-primary", reasoning_effort: "medium" } }) }));
});

test("保存模型失效且沒有主力時仍等待手選", async () => {
  localStorage.setItem("hybrid-agent.model.openai", "openai-missing");
  await renderChat();
  vi.mocked(fetch).mockResolvedValueOnce(json({ provider: "openai", models: [list("openai").models[1]] }));
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  expect(await screen.findByText("沒有合格主力模型")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題");
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeDisabled();
});

test("瀏覽器儲存不可用時仍可手選並送訊息", async () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("停用儲存"); });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("停用儲存"); });
  await renderChat();
  await userEvent.selectOptions(screen.getByLabelText("供應商"), "openai");
  await screen.findByRole("option", { name: "openai-primary" });
  await userEvent.click(screen.getByRole("button", { name: "其他模型（封存）" }));
  await userEvent.selectOptions(screen.getByLabelText("其他模型選擇"), "openai-other");
  await userEvent.type(screen.getByLabelText("訊息"), "合成問題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  expect(fetch).toHaveBeenLastCalledWith("/v1/chat/stream", expect.objectContaining({ body: JSON.stringify({ message: "合成問題", target: { provider: "openai", model: "openai-other" } }) }));
});
