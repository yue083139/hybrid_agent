import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";
import { DEFAULT_PREFERENCES, savePreferences, UI_PREFERENCES_KEY } from "./uiPreferences";

// workspace-sidebars 決策 2（M-181）、決策 9（M-188）：右側「對話設定」欄。
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const cid = "00000000-0000-4000-8000-000000000001";
const row = { id: cid, title: "會話甲", target: { provider: "ollama", model: "qwen3:4b", reasoning_effort: null }, revision: 0, created_at: "2026-12-09T00:00:00Z", updated_at: "2026-12-09T00:00:00Z", pending_request_id: null, turns: [] };

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/v1/conversations") { const { turns: _turns, ...summary } = row; void _turns; return json({ conversations: [summary] }); }
    if (url === `/v1/conversations/${cid}`) return json(row);
    if (url === "/v1/settings") return json({ high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" });
    if (url === "/v1/rules") return json({ rules: [] });
    if (url === "/v1/custom-instructions") return json({ code: "INSTRUCTIONS_NOT_SET" }, 404);
    if (url === "/v1/device-fit") return json({ vram_budget_ratio: 0.4, source: "DEFAULT" });
    if (url === "/v1/conversations/retention") return json({ retention_days: null, revision: 0, last_sweep: { status: "never", at: null, deleted: 0, compacted: false } });
    return json({ keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: false, last4: null, updated_at: null })) });
  }));
});
afterEach(() => vi.unstubAllGlobals());

const inspector = () => screen.getByRole("complementary", { name: "對話設定" });
function expectPreferences(panel: HTMLElement) {
  expect(within(panel).getByRole("combobox", { name: "送出鍵" })).toBeInTheDocument();
  for (const name of ["本地思考預設展開", "收到回答自動捲到底", "程式碼區塊自動換行"]) expect(within(panel).getByRole("checkbox", { name })).toBeInTheDocument();
}

test("臨時對話頁右側欄含供應商、模型與四項偏好；模型欄以 form 屬性綁回輸入表單（M-181）", async () => {
  await renderChat();
  const panel = inspector();
  expect(within(panel).getByRole("combobox", { name: "供應商" })).toBeInTheDocument();
  const model = within(panel).getByRole("textbox", { name: "模型 ID" }) as HTMLInputElement;
  expectPreferences(panel);
  const form = screen.getByRole("textbox", { name: "訊息" }).closest("form")!;
  expect(within(form).queryByRole("combobox", { name: "供應商" })).not.toBeInTheDocument();
  expect(model.form).toBe(form);
  expect(model).toBeRequired();
  await userEvent.clear(model);
  await userEvent.type(model, "不合格 模型");
  expect(model.validity.patternMismatch).toBe(true);
  expect(form.checkValidity()).toBe(false);
  expect(screen.getByText(/目前目標：Ollama（本地）・不合格 模型/)).toBeInTheDocument();
});

test("會話頁右側欄含會話供應商、模型、儲存模型與四項偏好（M-181）", async () => {
  render(<App />);
  const panel = inspector();
  expect(await within(panel).findByRole("combobox", { name: "會話供應商" })).toBeInTheDocument();
  const model = within(panel).getByRole("textbox", { name: "會話模型 ID" }) as HTMLInputElement;
  expect(model.form).toBe(screen.getByRole("textbox", { name: "會話訊息" }).closest("form"));
  expect(within(panel).getByRole("button", { name: "儲存模型" })).toBeInTheDocument();
  expectPreferences(panel);
});

test("側欄改送出鍵後設定頁同步，只寫既有介面偏好鍵（M-181）", async () => {
  await renderChat();
  await userEvent.selectOptions(within(inspector()).getByRole("combobox", { name: "送出鍵" }), "Enter 送出");
  await userEvent.click(within(inspector()).getByRole("checkbox", { name: "本地思考預設展開" }));
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "介面" }));
  const section = within(screen.getByRole("region", { name: "介面" }));
  expect(section.getByRole("combobox", { name: "送出鍵" })).toHaveValue("enter");
  expect(section.getByRole("checkbox", { name: "本地思考預設展開" })).toBeChecked();
  expect(Object.keys(localStorage)).toEqual([UI_PREFERENCES_KEY]);
});

test("收合對話設定欄：內容隱藏、展開鈕仍可見，點鈕不寫偏好（M-188）", async () => {
  await renderChat();
  const collapse = within(inspector()).getByRole("button", { name: "收合對話設定欄" });
  expect(collapse).toHaveAttribute("aria-expanded", "true");
  expect(collapse).toHaveAttribute("aria-controls", "chat-inspector");
  await userEvent.click(collapse);
  const expand = within(inspector()).getByRole("button", { name: "展開對話設定欄" });
  expect(expand).toBeVisible();
  expect(expand).toHaveAttribute("aria-expanded", "false");
  expect(inspector()).toHaveAttribute("data-collapsed", "true");
  expect(within(inspector()).queryByRole("combobox", { name: "供應商" })).not.toBeInTheDocument();
  expect(within(inspector()).queryByRole("checkbox", { name: "本地思考預設展開" })).not.toBeInTheDocument();
  expect(localStorage.length).toBe(0);
  await userEvent.click(expand);
  expect(within(inspector()).getByRole("combobox", { name: "供應商" })).toBeVisible();
  expect(localStorage.length).toBe(0);
});

test("初值依 inspectorOpen：設定頁關掉預設展開後，進臨時對話即收合（M-188）", async () => {
  savePreferences({ ...DEFAULT_PREFERENCES, inspectorOpen: false });
  await renderChat();
  expect(within(inspector()).getByRole("button", { name: "展開對話設定欄" })).toHaveAttribute("aria-expanded", "false");
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "介面" }));
  const toggle = within(screen.getByRole("region", { name: "介面" })).getByRole("checkbox", { name: "對話設定欄預設展開" });
  expect(toggle).not.toBeChecked();
  await userEvent.click(toggle);
  expect(JSON.parse(localStorage.getItem(UI_PREFERENCES_KEY)!).inspectorOpen).toBe(true);
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  expect(within(inspector()).getByRole("button", { name: "收合對話設定欄" })).toHaveAttribute("aria-expanded", "true");
});
