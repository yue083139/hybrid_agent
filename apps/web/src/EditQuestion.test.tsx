import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import Conversations from "./Conversations";
import { renderChat } from "./renderChat";
import { streamed } from "./streamTestUtils";

const settings = { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" };
const local = { answer: "本地回答內容", level: "SAFE", categories: ["NONE"], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.unstubAllGlobals());

function serve(chat: () => Response) {
  const bodies: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/v1/chat/stream") { bodies.push(JSON.parse(String(init?.body))); return streamed(chat()); }
    if (url === "/v1/settings") return json(settings);
    if (url === "/v1/conversations") return json({ conversations: [] });
    return json({});
  }));
  return bodies;
}

function select(editor: HTMLElement, start: number, end: number) {
  const walker = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT); const range = document.createRange(); let seen = 0;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const points = Array.from(node.textContent ?? ""); const units = (n: number) => points.slice(0, n).join("").length;
    if (start >= seen && start <= seen + points.length) range.setStart(node, units(start - seen));
    if (end >= seen && end <= seen + points.length) { range.setEnd(node, units(end - seen)); break; }
    seen += points.length;
  }
  const selection = window.getSelection()!; selection.removeAllRanges(); selection.addRange(range); fireEvent.mouseUp(editor);
}

test("臨時對話：編輯問題把原文放回輸入框並聚焦", async () => {
  serve(() => json(local));
  await renderChat();
  const box = screen.getByRole("textbox", { name: "訊息" });
  await userEvent.type(box, "合成問題甲");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await screen.findByText("本地回答內容");
  expect(box).toHaveValue("");
  await userEvent.click(screen.getByRole("button", { name: "編輯問題" }));
  expect(box).toHaveValue("合成問題甲");
  await vi.waitFor(() => expect(box).toHaveFocus());
});

test("有未送草稿時改標「以此問題取代草稿」，不默默蓋掉", async () => {
  serve(() => json(local));
  await renderChat();
  const box = screen.getByRole("textbox", { name: "訊息" });
  await userEvent.type(box, "合成問題乙");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await screen.findByText("本地回答內容");
  await userEvent.type(box, "另一段草稿");
  expect(screen.queryByRole("button", { name: "編輯問題" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "以此問題取代草稿" }));
  expect(box).toHaveValue("合成問題乙");
});

test("放回輸入框不得帶走草稿標記：之後送出不含舊碼位的放行標記（B-1 同型負例）", async () => {
  let fail = true;
  const bodies = serve(() => fail ? json({ code: "NOT_READY" }, 503) : json(local));
  await renderChat();
  const box = screen.getByRole("textbox", { name: "訊息" });
  await userEvent.type(box, "王小明身分證A123456789");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  const failed = await screen.findByRole("article", { name: "第 1 則訊息" });
  await within(failed).findByRole("alert");
  await userEvent.type(box, "這段草稿全部放行沒關係");
  await userEvent.click(screen.getByRole("button", { name: "標記後送出" }));
  select(screen.getByLabelText("標記原文"), 0, 11);
  await userEvent.click(within(screen.getByRole("toolbar", { name: "標記工具列" })).getByRole("button", { name: "放行" }));
  await userEvent.click(within(failed).getByRole("button", { name: "放回輸入框" }));
  expect(box).toHaveValue("王小明身分證A123456789");
  expect(screen.getByRole("button", { name: "標記後送出" })).toHaveAttribute("aria-pressed", "false");
  fail = false;
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await screen.findByText("本地回答內容");
  expect(bodies.at(-1)).not.toHaveProperty("marks");
});

test("會話頁：已完成輪次可編輯問題，放回該會話輸入框", async () => {
  const cid = "00000000-0000-4000-8000-000000000001";
  const target = { provider: "ollama", model: "qwen3:4b", reasoning_effort: null };
  const turn = { request_id: "00000000-0000-4000-8000-000000000101", message: "會話裡的舊問題", target, marks: [], revised_marks: null, status: "completed", result: local, context: { included_turns: 0, omitted_turns: 0, input_characters: 1 }, error_code: null, created_at: "2026-12-12T00:00:00Z" };
  const row = { id: cid, title: "會話甲", target, revision: 1, created_at: "2026-12-12T00:00:00Z", updated_at: "2026-12-12T00:00:00Z", pending_request_id: null };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/v1/settings") return json(settings);
    if (url === "/v1/conversations") return json({ conversations: [row] });
    if (url === `/v1/conversations/${cid}`) return json({ ...row, turns: [turn] });
    return json({});
  }));
  render(<Conversations />);
  const box = await screen.findByLabelText("會話訊息");
  await userEvent.click(await screen.findByRole("button", { name: "編輯問題" }));
  expect(box).toHaveValue("會話裡的舊問題");
});
