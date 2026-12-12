import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";
import { DEFAULT_PREFERENCES, savePreferences, UI_PREFERENCES_KEY } from "./uiPreferences";

const settings = { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" };
const local = { answer: "本地回答內容", level: "SAFE", categories: ["NONE"], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let hidden = false;
const shown: { title: string; options?: NotificationOptions }[] = [];
class FakeNotification {
  static permission: NotificationPermission = "granted";
  static requestPermission = vi.fn(async () => FakeNotification.permission);
  constructor(title: string, options?: NotificationOptions) { shown.push({ title, options }); }
}

beforeEach(() => {
  hidden = false;
  shown.length = 0;
  FakeNotification.permission = "granted";
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
  vi.stubGlobal("Notification", FakeNotification);
  document.title = "hybrid_agent";
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

function serve(chat: () => Response) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/v1/chat") return chat();
    if (url === "/v1/settings") return json(settings);
    if (url === "/v1/conversations") return json({ conversations: [] });
    return json({});
  }));
}

async function ask(text: string) {
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), text);
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
}

test("偏好開啟且分頁在背景：回覆完成發固定字樣通知、不含問題或回答，標題加註，回到分頁即還原", async () => {
  savePreferences({ ...DEFAULT_PREFERENCES, notifyDone: true });
  serve(() => json(local));
  await renderChat();
  hidden = true;
  await ask("合成問題甲");
  await screen.findByText("本地回答內容");
  expect(shown).toEqual([{ title: "hybrid_agent", options: { body: "回覆已完成", tag: "hybrid-agent-reply" } }]);
  expect(JSON.stringify(shown)).not.toMatch(/合成問題甲|本地回答內容/);
  expect(document.title).toBe("（已回覆）hybrid_agent");
  hidden = false;
  document.dispatchEvent(new Event("visibilitychange"));
  expect(document.title).toBe("hybrid_agent");
});

test("失敗也提示，但字樣不同", async () => {
  savePreferences({ ...DEFAULT_PREFERENCES, notifyDone: true });
  serve(() => json({ code: "NOT_READY" }, 503));
  await renderChat();
  hidden = true;
  await ask("合成問題乙");
  await within(await screen.findByRole("article", { name: "第 1 則訊息" })).findByRole("alert");
  expect(shown.map((n) => n.options?.body)).toEqual(["請求未完成，請回到頁面查看"]);
});

test("預設關閉：背景完成也不通知、不改標題", async () => {
  serve(() => json(local));
  await renderChat();
  hidden = true;
  await ask("合成問題丙");
  await screen.findByText("本地回答內容");
  expect(shown).toEqual([]);
  expect(document.title).toBe("hybrid_agent");
});

test("分頁在前景時不通知", async () => {
  savePreferences({ ...DEFAULT_PREFERENCES, notifyDone: true });
  serve(() => json(local));
  await renderChat();
  await ask("合成問題丁");
  await screen.findByText("本地回答內容");
  expect(shown).toEqual([]);
  expect(document.title).toBe("hybrid_agent");
});

test("瀏覽器拒絕通知時只改標題；設定頁開啟偏好才要權限並說明退回方式", async () => {
  FakeNotification.permission = "default";
  FakeNotification.requestPermission.mockImplementation(async () => { FakeNotification.permission = "denied"; return "denied"; });
  serve(() => json(local));
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "介面" }));
  expect(FakeNotification.requestPermission).not.toHaveBeenCalled();
  await userEvent.click(await screen.findByRole("checkbox", { name: "背景分頁回覆完成時提示" }));
  expect(FakeNotification.requestPermission).toHaveBeenCalledTimes(1);
  expect(await screen.findByText("瀏覽器未允許通知，只在分頁標題加註「（已回覆）」。")).toBeInTheDocument();
  expect(JSON.parse(localStorage.getItem(UI_PREFERENCES_KEY) ?? "{}").notifyDone).toBe(true);
});
