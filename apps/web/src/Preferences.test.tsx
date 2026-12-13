import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";
import ChatResult from "./ChatResult";
import Conversations from "./Conversations";
import { parseChat } from "./api";
import { DEFAULT_PREFERENCES, savePreferences, UI_PREFERENCES_KEY } from "./uiPreferences";
import { streamed } from "./streamTestUtils";

const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const settings = { high_risk_action: "LOCAL", classifier_model: "qwen3:14b" };
const keys = { keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: false, last4: null, updated_at: null })) };
const local = { answer: "合成正文", level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };
const root = () => document.documentElement;

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => url === "/v1/chat/stream" ? streamed(response(local)) : response(url === "/v1/settings" ? settings : url === "/v1/conversations" ? { conversations: [] } : keys)));
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

async function interfaceSection() {
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "介面" }));
  return screen.getByRole("region", { name: "介面" });
}

test("未保存偏好時 <html> 屬性等於現況且不寫儲存", () => {
  const spy = vi.spyOn(Storage.prototype, "setItem");
  render(<App />);
  expect(root().dataset.theme).toBe("light");
  expect(root().dataset.fontSize).toBe("medium");
  expect(root().dataset.codeWrap).toBe("true");
  expect(spy).not.toHaveBeenCalled();
});

test("設定頁「介面」區塊八項即時生效並保存", async () => {
  render(<App />);
  const section = within(await interfaceSection());
  await userEvent.selectOptions(section.getByLabelText("主題"), "淺色");
  expect(root().dataset.theme).toBe("light");
  await userEvent.selectOptions(section.getByLabelText("訊息字級"), "大");
  expect(root().dataset.fontSize).toBe("large");
  await userEvent.click(section.getByLabelText("程式碼區塊自動換行"));
  expect(root().dataset.codeWrap).toBe("false");
  await userEvent.click(section.getByLabelText("本地思考預設展開"));
  await userEvent.click(section.getByLabelText("收到回答自動捲到底"));
  await userEvent.click(section.getByLabelText("會話欄預設展開"));
  await userEvent.click(section.getByLabelText("對話設定欄預設展開"));
  await userEvent.selectOptions(section.getByLabelText("送出鍵"), "Enter 送出");
  expect(JSON.parse(localStorage.getItem(UI_PREFERENCES_KEY)!)).toEqual({
    thinkingOpen: true, theme: "light", fontSize: "large", sendKey: "enter", autoScroll: true, codeWrap: false, sidebarOpen: false, inspectorOpen: false, notifyDone: false,
  });
  await userEvent.click(section.getByRole("button", { name: "還原預設" }));
  expect(root().dataset.theme).toBe("light");
  expect(JSON.parse(localStorage.getItem(UI_PREFERENCES_KEY)!)).toEqual(DEFAULT_PREFERENCES);
});

test("跟隨系統依 prefers-color-scheme 解析並監聽變化", async () => {
  let listener: ((e: { matches: boolean }) => void) | undefined;
  const query = { matches: true, addEventListener: (_: string, fn: (e: { matches: boolean }) => void) => { listener = fn; }, removeEventListener: vi.fn() };
  vi.stubGlobal("matchMedia", vi.fn(() => query));
  savePreferences({ ...DEFAULT_PREFERENCES, theme: "system" });
  render(<App />);
  expect(window.matchMedia).toHaveBeenCalledWith("(prefers-color-scheme: light)");
  expect(root().dataset.theme).toBe("light");
  const { act } = await import("@testing-library/react");
  act(() => { query.matches = false; listener!({ matches: false }); });
  expect(root().dataset.theme).toBe("dark");
});

test("思考區塊依偏好預設展開", () => {
  savePreferences({ ...DEFAULT_PREFERENCES, thinkingOpen: true });
  const { container } = render(<ChatResult message="合成問題" result={parseChat({ ...local, thinking: "合成思考" })} />);
  expect((container.querySelector("details.thinking") as HTMLDetailsElement).open).toBe(true);
});

test("回答中的三反引號區段以純文字程式碼區塊呈現", () => {
  const answer = "前文\n```ts\nconst x = '<img src=x onerror=alert(1)>';\n```\n後文";
  const { container } = render(<ChatResult message="合成問題" result={parseChat({ ...local, answer })} />);
  const blocks = container.querySelectorAll(".answer pre.code-block");
  expect(blocks).toHaveLength(1);
  expect(blocks[0].textContent).toBe("const x = '<img src=x onerror=alert(1)>';");
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelector(".answer")!.textContent).toContain("前文");
  expect(container.querySelector(".answer")!.textContent).toContain("後文");
  expect(container.querySelector(".answer")!.textContent).not.toContain("```");
});

test("圍欄行的語言標籤以純文字保留在畫面上", () => {
  const answer = "```python\nprint(1)\n```";
  const { container } = render(<ChatResult message="合成問題" result={parseChat({ ...local, answer })} />);
  expect(container.querySelector(".answer .code-label")!.textContent).toBe("python");
  expect(container.querySelector(".answer")!.textContent).toContain("python");
  expect(container.querySelector("pre.code-block")!.textContent).toBe("print(1)");
});

test("未閉合圍欄與無圍欄回答維持純文字", () => {
  for (const answer of ["```\n未閉合", "一般回答"]) {
    const { container, unmount } = render(<ChatResult message="合成問題" result={parseChat({ ...local, answer })} />);
    expect(container.querySelector("pre.code-block")).toBeNull();
    expect(container.querySelector(".answer")!.textContent).toBe(answer);
    unmount();
  }
});

test.each([[true, 1], [false, 0]])("自動捲動 %s 時收到回答後捲動", async (autoScroll, atLeast) => {
  // 只捲最後一則卡片會讓輸入框留在視窗外（2026-12-09 真瀏覽器實測差 463px），須捲整頁到底。
  const scroll = vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  savePreferences({ ...DEFAULT_PREFERENCES, autoScroll });
  await renderChat();
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), "你好");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await screen.findByText("合成正文");
  await new Promise((resolve) => requestAnimationFrame(() => resolve(null)));
  if (atLeast) expect(scroll).toHaveBeenCalledWith(expect.objectContaining({ top: document.documentElement.scrollHeight })); else expect(scroll).not.toHaveBeenCalled();
  scroll.mockRestore();
});

test.each([[false, true], [true, false]])("會話欄預設展開＝%s", async (sidebarOpen, hidden) => {
  savePreferences({ ...DEFAULT_PREFERENCES, sidebarOpen });
  const { container } = render(<Conversations />);
  await screen.findByText("尚無保存的會話。");
  expect((container.querySelector("#history-sidebar") as HTMLElement).hidden).toBe(hidden);
});
