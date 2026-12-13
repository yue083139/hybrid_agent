import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderChat } from "./renderChat";
import Conversations from "./Conversations";
import { DEFAULT_PREFERENCES, savePreferences, type UiPreferences } from "./uiPreferences";
import { streamed } from "./streamTestUtils";

const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const local = { answer: "合成正文", level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };
const chats = () => vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith("/chat/stream")).length;

beforeEach(() => vi.stubGlobal("fetch", vi.fn(async (url: string) => String(url).endsWith("/chat/stream") ? streamed(response(local)) : response(local))));
afterEach(() => vi.unstubAllGlobals());

async function typed(sendKey: UiPreferences["sendKey"]) {
  savePreferences({ ...DEFAULT_PREFERENCES, sendKey });
  await renderChat();
  const box = screen.getByRole("textbox", { name: "訊息" });
  await userEvent.type(box, "合成訊息");
  return box;
}

test.each([
  ["ctrl-enter", {}, 0], ["ctrl-enter", { ctrlKey: true }, 1], ["ctrl-enter", { metaKey: true }, 1],
  ["enter", {}, 1], ["enter", { shiftKey: true }, 0],
] as const)("送出鍵 %s，修飾 %o ⇒ 送出 %i 次", async (sendKey, modifiers, expected) => {
  const box = await typed(sendKey);
  fireEvent.keyDown(box, { key: "Enter", ...modifiers });
  if (expected) await screen.findByText("合成正文");
  expect(chats()).toBe(expected);
});

test.each([
  ["enter", { isComposing: true }], ["enter", { keyCode: 229 }],
  ["ctrl-enter", { ctrlKey: true, isComposing: true }], ["ctrl-enter", { ctrlKey: true, keyCode: 229 }],
] as const)("組字中（%s，%o）按 Enter 不送出", async (sendKey, flags) => {
  const box = await typed(sendKey);
  fireEvent.keyDown(box, { key: "Enter", ...flags });
  await Promise.resolve();
  expect(chats()).toBe(0);
  expect(box).toHaveValue("合成訊息");
});

test("送出鈕停用時按鍵不送出", async () => {
  savePreferences({ ...DEFAULT_PREFERENCES, sendKey: "enter" });
  await renderChat();
  fireEvent.keyDown(screen.getByRole("textbox", { name: "訊息" }), { key: "Enter" });
  await Promise.resolve();
  expect(chats()).toBe(0);
});

test("會話頁輸入框同樣依送出鍵送出、組字中不送出", async () => {
  const id = "00000000-0000-4000-8000-000000000001";
  const row = { id, title: "會話甲", target: { provider: "ollama", model: "qwen3:4b", reasoning_effort: null }, revision: 0, created_at: "2026-10-10T00:00:00Z", updated_at: "2026-10-10T00:00:00Z", pending_request_id: null, turns: [] };
  vi.mocked(fetch).mockImplementation(async (path) => {
    const url = String(path);
    if (url === "/v1/conversations") { const { turns: _turns, ...summary } = row; void _turns; return response({ conversations: [summary] }); }
    if (url.endsWith("/chat/stream")) return response({ code: "INTERNAL" }, 500);
    return response(row);
  });
  savePreferences({ ...DEFAULT_PREFERENCES, sendKey: "enter" });
  render(<Conversations />);
  const box = await screen.findByLabelText("會話訊息");
  await userEvent.type(box, "合成訊息");
  fireEvent.keyDown(box, { key: "Enter", isComposing: true });
  await Promise.resolve();
  expect(chats()).toBe(0);
  fireEvent.keyDown(box, { key: "Enter" });
  await vi.waitFor(() => expect(chats()).toBe(1));
});
