import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";
import { streamed } from "./streamTestUtils";

const settings = { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" };
const local = { answer: "本地回答內容", level: "SAFE", categories: ["NONE"], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const id = "00000000-0000-4000-8000-000000000001";
const row = { id, title: "會話甲", target: { provider: "ollama", model: "qwen3:4b", reasoning_effort: null }, revision: 0, created_at: "2026-12-12T00:00:00Z", updated_at: "2026-12-12T00:00:00Z", pending_request_id: null };

afterEach(() => vi.unstubAllGlobals());

function serve(chat: (body: Record<string, unknown>) => Promise<Response>) {
  const bodies: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/v1/chat/stream") { const body = JSON.parse(String(init?.body)); bodies.push(body); return streamed(chat(body)); }
    if (url === "/v1/settings") return json(settings);
    if (url === "/v1/conversations") return json({ conversations: [row] });
    if (url === `/v1/conversations/${id}`) return json({ ...row, turns: [] });
    return json({});
  }));
  return bodies;
}

test("等待回覆時輸入框仍可輸入，送出鈕停用並說明原因", async () => {
  let release: (r: Response) => void = () => {};
  serve(() => new Promise((resolve) => { release = resolve; }));
  await renderChat();
  const box = screen.getByRole("textbox", { name: "訊息" });
  await userEvent.type(box, "第一題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  expect(box).toBeEnabled();
  await userEvent.type(box, "第二題");
  const submit = screen.getByRole("button", { name: "處理中…" });
  expect(submit).toBeDisabled();
  expect(submit).toHaveAccessibleDescription("正在等待上一則回覆");
  release(json(local));
  await screen.findByText("本地回答內容");
  expect(box).toHaveValue("第二題");
});

test("送出失敗時可原樣重試，或把原文放回輸入框", async () => {
  let fail = true;
  const bodies = serve(async () => fail ? json({ code: "NOT_READY" }, 503) : json(local));
  await renderChat();
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), "失敗的問題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  const failed = await screen.findByRole("article", { name: "第 1 則訊息" });
  await within(failed).findByRole("alert");
  await userEvent.click(within(failed).getByRole("button", { name: "放回輸入框" }));
  expect(screen.getByRole("textbox", { name: "訊息" })).toHaveValue("失敗的問題");
  fail = false;
  await userEvent.click(within(failed).getByRole("button", { name: "重試" }));
  await screen.findByText("本地回答內容");
  expect(bodies.map((b) => b.message)).toEqual(["失敗的問題", "失敗的問題"]);
});

test("臨時對話顯示碼位數，並說明每則獨立、不帶前文", async () => {
  serve(async () => json(local));
  await renderChat();
  expect(screen.getByText(/每則獨立判定與回答，不帶前文/)).toBeInTheDocument();
  expect(screen.getByText("0／11,000")).toBeInTheDocument();
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), "𠀀a");
  expect(screen.getByText("2／11,000")).toBeInTheDocument();
});

test("切到其他頁再回來，會話頁的草稿與選取仍在", async () => {
  serve(async () => json(local));
  render(<App />);
  const box = await screen.findByLabelText("會話訊息");
  await userEvent.type(box, "還沒送的草稿");
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  expect(screen.queryByRole("textbox", { name: "會話訊息" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "會話" }));
  expect(screen.getByLabelText("會話訊息")).toHaveValue("還沒送的草稿");
});
