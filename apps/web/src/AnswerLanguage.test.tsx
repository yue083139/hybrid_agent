import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { parseAnswerLanguage } from "./api";
import SettingsPage from "./SettingsPage";

// answer-language D8（M-219）：單選、只送列舉、失敗保留原選擇、FALLBACK 提示；介面不出現固定句原文。
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const keys = { keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: false, last4: null, updated_at: null })) };
const LINES = ["所有問題請以繁體中文回答", "Answer all questions in English", "简体中文回答"]; // zh-hant: allow

function stub(initial: unknown, putReply?: Response) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/v1/answer-language" && init?.method === "PUT") return putReply ?? response({ language: JSON.parse(String(init.body)).language, source: "RUNTIME" });
    if (url === "/v1/answer-language") return response(initial);
    if (url === "/v1/settings") return response({ high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" });
    if (url === "/v1/rules") return response({ rules: [] });
    if (url === "/v1/custom-instructions") return response({ code: "INSTRUCTIONS_NOT_SET" }, 404);
    if (url === "/v1/device-fit") return response({ vram_budget_ratio: 0.4, source: "DEFAULT" });
    if (url === "/v1/conversations/retention") return response({ retention_days: null, revision: 0, last_sweep: { status: "never", at: null, deleted: 0, compacted: false } });
    return response(keys);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
afterEach(() => vi.unstubAllGlobals());

async function group() {
  await userEvent.click(screen.getByRole("button", { name: "模型" }));
  return within(await screen.findByRole("radiogroup", { name: "偏好回答語言" }));
}

const puts = (fetchMock: ReturnType<typeof stub>) => fetchMock.mock.calls.filter(([url, init]) => url === "/v1/answer-language" && init?.method === "PUT");

test("四個選項，預設不指定", async () => {
  stub({ language: "NONE", source: "DEFAULT" });
  render(<SettingsPage />);
  const g = await group();
  expect(g.getAllByRole("radio").map((r) => r.closest("label")!.textContent)).toEqual(["不指定", "繁體中文", "簡體中文", "英文"]);
  expect(g.getByRole("radio", { name: "不指定" })).toBeChecked();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("選英文即送出，本體只含列舉，成功後為已選", async () => {
  const fetchMock = stub({ language: "NONE", source: "DEFAULT" });
  render(<SettingsPage />);
  const g = await group();
  await userEvent.click(g.getByRole("radio", { name: "英文" }));
  expect(await screen.findByText("已儲存回答語言")).toBeInTheDocument();
  const [call] = puts(fetchMock);
  expect(JSON.parse(String(call[1]!.body))).toEqual({ language: "EN" });
  expect((call[1]!.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  expect(g.getByRole("radio", { name: "英文" })).toBeChecked();
  for (const line of LINES) expect(document.body.textContent).not.toContain(line);
});

test("寫入失敗保留原選擇並顯示錯誤", async () => {
  stub({ language: "ZH_HANT", source: "RUNTIME" }, response({ code: "SETTINGS_UNAVAILABLE" }, 503));
  render(<SettingsPage />);
  const g = await group();
  expect(g.getByRole("radio", { name: "繁體中文" })).toBeChecked();
  await userEvent.click(g.getByRole("radio", { name: "簡體中文" }));
  expect(await screen.findByRole("alert")).toBeInTheDocument();
  expect(g.getByRole("radio", { name: "繁體中文" })).toBeChecked();
  expect(g.getByRole("radio", { name: "簡體中文" })).not.toBeChecked();
});

test("FALLBACK 顯示提示", async () => {
  stub({ language: "NONE", source: "FALLBACK" });
  render(<SettingsPage />);
  await group();
  expect(screen.getByText("設定檔無法讀取，暫以「不指定」處理；重新選擇即可恢復。")).toBeInTheDocument();
});

test("解析器拒絕契約外形狀", () => {
  expect(parseAnswerLanguage({ language: "EN", source: "RUNTIME" })).toEqual({ language: "EN", source: "RUNTIME" });
  for (const bad of [{ language: "FR", source: "RUNTIME" }, { language: "EN", source: "ENV" }, { language: "EN" }, { language: "EN", source: "RUNTIME", line: "x" }]) {
    expect(() => parseAnswerLanguage(bad)).toThrow();
  }
});
