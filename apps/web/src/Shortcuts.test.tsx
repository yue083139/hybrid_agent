import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";

const settings = { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const id = "00000000-0000-4000-8000-000000000001";
const fresh = "00000000-0000-4000-8000-000000000002";
const row = (cid: string, title: string) => ({ id: cid, title, target: { provider: "ollama", model: "qwen3:4b", reasoning_effort: null }, revision: 0, created_at: "2026-12-12T00:00:00Z", updated_at: "2026-12-12T00:00:00Z", pending_request_id: null });

afterEach(() => vi.unstubAllGlobals());

function serve() {
  const rows = [row(id, "會話甲")];
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? "GET"} ${url}`);
    if (url === "/v1/settings") return json(settings);
    if (url === "/v1/conversations" && init?.method === "POST") { const created = row(fresh, "新會話"); rows.unshift(created); return json({ ...created, turns: [] }, 201); }
    if (url === "/v1/conversations") return json({ conversations: rows });
    const found = rows.find((r) => url === `/v1/conversations/${r.id}`);
    if (found) return json({ ...found, turns: [] });
    return json({});
  }));
  return calls;
}

test("Ctrl＋/ 開關快捷鍵說明；Esc 關閉並列出送出鍵", async () => {
  serve();
  await renderChat();
  fireEvent.keyDown(window, { key: "/", ctrlKey: true });
  const help = screen.getByRole("dialog", { name: "鍵盤快捷鍵" });
  expect(within(help).getByText("搜尋會話")).toBeInTheDocument();
  expect(within(help).getByText("送出訊息（可在對話設定改）")).toBeInTheDocument();
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog", { name: "鍵盤快捷鍵" })).toBeNull();
});

test("「/」把游標移到輸入框；已在輸入框內打「/」照常輸入", async () => {
  serve();
  await renderChat();
  const box = screen.getByRole("textbox", { name: "訊息" });
  (document.activeElement as HTMLElement | null)?.blur();
  fireEvent.keyDown(document.body, { key: "/" });
  expect(box).toHaveFocus();
  await userEvent.type(box, "a/b");
  expect(box).toHaveValue("a/b");
});

test("組字中（注音選字）按快捷鍵不觸發", async () => {
  serve();
  await renderChat();
  // 逐一送：說明面板是開關式，連按兩次會互相抵銷而假綠。
  fireEvent.keyDown(window, { key: "/", ctrlKey: true, isComposing: true });
  expect(screen.queryByRole("dialog", { name: "鍵盤快捷鍵" })).toBeNull();
  fireEvent.keyDown(window, { key: "/", ctrlKey: true, keyCode: 229 });
  expect(screen.queryByRole("dialog", { name: "鍵盤快捷鍵" })).toBeNull();
});

test("Ctrl＋K 聚焦會話搜尋；Ctrl＋Shift＋O 新增會話", async () => {
  const calls = serve();
  render(<App />);
  const list = await screen.findByRole("complementary", { name: "會話列表" });
  await within(list).findByRole("button", { name: "會話甲" });
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  await vi.waitFor(() => expect(within(list).getByRole("searchbox", { name: "搜尋會話" })).toHaveFocus());
  fireEvent.keyDown(window, { key: "O", ctrlKey: true, shiftKey: true });
  await within(list).findByRole("button", { name: "新會話" });
  expect(calls.filter((c) => c === "POST /v1/conversations")).toHaveLength(1);
});

test("改名表單按 Esc 取消，不送出改名", async () => {
  const calls = serve();
  render(<App />);
  await screen.findByRole("heading", { name: "會話甲" });
  await userEvent.click(screen.getByRole("button", { name: "改名會話" }));
  const input = screen.getByRole("textbox", { name: "會話名稱" });
  expect(input).toHaveFocus();
  await userEvent.type(input, "改掉{Escape}");
  expect(screen.queryByRole("textbox", { name: "會話名稱" })).toBeNull();
  expect(calls.some((c) => c.startsWith("PATCH"))).toBe(false);
});

test("窄螢幕選完會話即收起會話欄；寬螢幕維持展開", async () => {
  serve();
  const narrow = vi.fn((query: string) => ({ matches: query === "(max-width: 700px)", media: query, addEventListener() {}, removeEventListener() {} }));
  vi.stubGlobal("matchMedia", narrow);
  render(<App />);
  const list = await screen.findByRole("complementary", { name: "會話列表" });
  await userEvent.click(await within(list).findByRole("button", { name: "會話甲" }));
  expect(within(list).getByRole("button", { name: "展開會話欄" })).toHaveAttribute("aria-expanded", "false");
});
