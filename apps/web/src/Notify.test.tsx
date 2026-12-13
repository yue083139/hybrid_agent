import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import Conversations from "./Conversations";
import { renderChat } from "./renderChat";
import { DEFAULT_PREFERENCES, savePreferences, UI_PREFERENCES_KEY } from "./uiPreferences";
import { streamed } from "./streamTestUtils";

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
    if (url === "/v1/chat/stream") return streamed(chat());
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

test("會話頁：回覆已存檔後即使重新整理列表失敗，仍發成功字樣（評審 m-1）", async () => {
  savePreferences({ ...DEFAULT_PREFERENCES, notifyDone: true });
  const cid = "00000000-0000-4000-8000-000000000001";
  const target = { provider: "ollama", model: "qwen3:4b", reasoning_effort: null };
  const row = { id: cid, title: "會話甲", target, revision: 0, created_at: "2026-12-12T00:00:00Z", updated_at: "2026-12-12T00:00:00Z", pending_request_id: null };
  let listCalls = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/v1/settings") return json(settings);
    if (url === "/v1/conversations") return ++listCalls > 1 ? json({ code: "STORAGE_UNAVAILABLE" }, 503) : json({ conversations: [row] });
    if (url === `/v1/conversations/${cid}/chat/stream`) {
      const body = JSON.parse(String(init?.body));
      const turn = { request_id: body.request_id, message: body.message, target, marks: [], revised_marks: null, status: "completed", result: local, context: { included_turns: 0, omitted_turns: 0, input_characters: 1 }, error_code: null, created_at: "2026-12-12T00:00:00Z" };
      return streamed(json({ conversation_id: cid, revision: 1, turn }));
    }
    if (url === `/v1/conversations/${cid}`) return json({ ...row, turns: [] });
    return json({});
  }));
  render(<Conversations />);
  const box = await screen.findByLabelText("會話訊息");
  hidden = true;
  await userEvent.type(box, "合成問題戊");
  await userEvent.click(screen.getByRole("button", { name: "送出會話訊息" }));
  await vi.waitFor(() => expect(shown.length).toBeGreaterThan(0));
  expect(shown.map((n) => n.options?.body)).toEqual(["回覆已完成"]);
});
