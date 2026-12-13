import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderChat } from "./renderChat";
import Conversations from "./Conversations";
import { contentDigest } from "./BlockReview";
import SettingsPage from "./SettingsPage";
import { streamed } from "./streamTestUtils";

const response = (body: unknown, status = 200) => new Response(body === null ? null : JSON.stringify(body), { status });
const blocked = {
  answer: null, level: "HIGH_RISK", categories: ["CONTRACT"], spans: [], route: "BLOCK", requested_provider: "openai", sources: [],
  reason_code: "SEMANTIC_RULE",
  highlights: [{ start: 2, end: 4, kind: "BLOCK", source: "SEMANTIC" }, { start: 5, end: 7, kind: "MASK", source: "RULE" }, { start: 8, end: 10, kind: "ALLOW", source: "ALLOW_LIST" }],
};
const ok = { answer: "雲端回答", level: "SAFE", categories: [], spans: [], highlights: [], reason_code: "USER_OVERRIDE", route: "CLOUD", requested_provider: "openai", sources: [] };
const models = { provider: "openai", models: [{ id: "m1", tier: "primary", supported_reasoning_efforts: [], default_reasoning_effort: null }] };
const MESSAGE = "請看合約與王小明的簡介內容";

type Call = { url: string; body: Record<string, unknown> | null; method: string };
let calls: Call[] = [];
let chatReplies: unknown[] = [];

function install(extra: (url: string, init?: RequestInit) => Response | undefined = () => undefined) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const body = init?.body ? JSON.parse(init.body as string) : null;
    calls.push({ url, body, method: init?.method ?? "GET" });
    const custom = extra(url, init);
    if (custom) return url.endsWith("/chat/stream") ? streamed(custom) : custom;
    if (url === "/v1/providers/openai/models") return response(models);
    if (url === "/v1/chat/stream") return streamed(response(chatReplies.shift() ?? ok));
    if (url === "/v1/rules" && init?.method === "POST") return response({ id: "0".repeat(32), list: body.list, text: body.text, created_at: "2026-12-05T00:00:00Z" }, 201);
    return response({});
  }));
}
afterEach(() => vi.unstubAllGlobals());

async function sendCloud(message = MESSAGE) {
  await renderChat();
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "供應商" }), "openai");
  await screen.findByRole("option", { name: "m1" });
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "OpenAI 模型" }), "m1");
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), message);
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  // 編修控制在「編輯風險」彈窗內（workspace-sidebars 決策 5）；卡片上另有一份唯讀原文。
  await userEvent.click(await screen.findByRole("button", { name: "編輯風險" }));
  return within(screen.getByRole("dialog", { name: "編輯風險" })).getByLabelText("標記原文");
}

function select(editor: HTMLElement, start: number, end: number) {
  const walker = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  let seen = 0;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const points = Array.from(node.textContent ?? "");
    const units = (n: number) => points.slice(0, n).join("").length;
    if (start >= seen && start <= seen + points.length) range.setStart(node, units(start - seen));
    if (end >= seen && end <= seen + points.length) { range.setEnd(node, units(end - seen)); break; }
    seen += points.length;
  }
  const selection = window.getSelection()!;
  selection.removeAllRanges();
  selection.addRange(range);
  fireEvent.mouseUp(editor);
}

test("雜湊與後端固定向量一致", async () => {
  expect(await contentDigest("王小明請假", [{ start: 0, end: 3, action: "MASK" }])).toBe("f09b2ba2c497c07abf1cd4febc85159d49e64f652bc8b80e9d6fc5baf09c87c1");
  expect(await contentDigest("普通文字", [])).toBe("8b4183bfb589ea15eea8dfddc0f11a972ee8d38ffebdbec6aec616e5e584c162");
  expect(await contentDigest("a😀b", [{ start: 2, end: 3, action: "BLOCK" }, { start: 0, end: 1, action: "ALLOW" }])).toBe("22f98ecce689b8abaf7e97c1846a0428b2659532249f19890e3bf4d61acee34c");
});

test("依 highlights 上紅黃綠", async () => {
  chatReplies = [blocked];
  install();
  const editor = await sendCloud();
  expect(editor.querySelector(".hl-block")).toHaveTextContent("合約");
  expect(editor.querySelector(".hl-mask")).toHaveTextContent("王小");
  expect(editor.querySelector(".hl-allow")).toHaveTextContent("的簡");
});

test("選取後改標記並依標記重新送出", async () => {
  chatReplies = [blocked, ok];
  install();
  const editor = await sendCloud();
  select(editor, 5, 8);
  await userEvent.click(within(screen.getByRole("toolbar", { name: "標記工具列" })).getByRole("button", { name: "遮罩" }));
  await userEvent.click(screen.getByRole("button", { name: "依標記重新送出" }));
  await waitFor(() => expect(calls.filter((c) => c.url === "/v1/chat/stream")).toHaveLength(2));
  const resent = calls.filter((c) => c.url === "/v1/chat/stream")[1].body!;
  expect(resent.message).toBe(MESSAGE);
  expect(resent.marks).toEqual([{ start: 5, end: 8, action: "MASK" }]);
  expect(resent.override).toBeUndefined();
});

test("送出前可在預覽標記", async () => {
  install();
  await renderChat();
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), "王小明請假");
  await userEvent.click(screen.getByRole("button", { name: "標記後送出" }));
  select(screen.getByLabelText("標記原文"), 0, 3);
  await userEvent.click(within(screen.getByRole("toolbar", { name: "標記工具列" })).getByRole("button", { name: "標為高危" }));
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await waitFor(() => expect(calls.some((c) => c.url === "/v1/chat/stream")).toBe(true));
  expect(calls.find((c) => c.url === "/v1/chat/stream")!.body!.marks).toEqual([{ start: 0, end: 3, action: "BLOCK" }]);
});

test("被擋輪三按鈕依序且主按鈕在前", async () => {
  chatReplies = [blocked];
  install();
  await sendCloud();
  const names = screen.getAllByRole("button").map((b) => b.textContent).filter((t) => ["自動替換為占位符後送出", "本機處理", "原文照送（憑證仍遮罩）", "依標記重新送出"].includes(t ?? ""));
  expect(names).toEqual(["自動替換為占位符後送出", "本機處理", "原文照送（憑證仍遮罩）", "依標記重新送出"]);
  expect(screen.getByRole("button", { name: "自動替換為占位符後送出" })).toHaveClass("primary");
  expect(document.body).not.toHaveTextContent("紅色片段會以遮罩送出");
});

test("確定性層擋下時自動替換先開框並明示未標示的部分以原文送出", async () => {
  chatReplies = [blocked, ok];
  install();
  await sendCloud();
  await userEvent.click(screen.getByRole("button", { name: "自動替換為占位符後送出" }));
  const dialog = screen.getByRole("dialog", { name: "確認送出" });
  expect(dialog).toHaveTextContent("本地模型沒有判定其餘文字，未標示的部分以原文送出");
  expect(calls.filter((c) => c.url === "/v1/chat/stream")).toHaveLength(1);
  await userEvent.click(within(dialog).getByRole("button", { name: "確認送出" }));
  await waitFor(() => expect(calls.filter((c) => c.url === "/v1/chat/stream")).toHaveLength(2));
  const body = calls.filter((c) => c.url === "/v1/chat/stream")[1].body!;
  expect(body.override).toEqual({
    mode: "MASK_ALL", content_sha256: await contentDigest(MESSAGE, []), acknowledged_reason: "SEMANTIC_RULE", acknowledged_categories: ["CONTRACT"],
  });
  expect(await screen.findByText("雲端回答")).toBeInTheDocument();
});

test.each(["USER_BLOCK", "PROMPT_INJECTION", "INPUT_TOO_LONG", "CLASSIFIER_UNAVAILABLE", "CLASSIFIER_INVALID_OUTPUT", "CLASSIFIER_TRUNCATED", "UNMATCHED", "LOCAL_UNAVAILABLE"])("原因碼 %s 自動替換先開框", async (reason) => {
  chatReplies = [{ ...blocked, reason_code: reason }];
  install();
  await sendCloud();
  await userEvent.click(screen.getByRole("button", { name: "自動替換為占位符後送出" }));
  expect(screen.getByRole("dialog", { name: "確認送出" })).toBeInTheDocument();
  expect(calls.filter((c) => c.url === "/v1/chat/stream")).toHaveLength(1);
});

test("反例：模型完整判過的 MODEL_FLAGGED 自動替換直接以 MASK_ALL 送出", async () => {
  chatReplies = [{ ...blocked, reason_code: "MODEL_FLAGGED", categories: ["COMPANY_CONFIDENTIAL"] }, ok];
  install();
  await sendCloud();
  await userEvent.click(screen.getByRole("button", { name: "自動替換為占位符後送出" }));
  await waitFor(() => expect(calls.filter((c) => c.url === "/v1/chat/stream")).toHaveLength(2));
  expect(screen.queryByRole("dialog", { name: "確認送出" })).not.toBeInTheDocument();
  expect((calls.filter((c) => c.url === "/v1/chat/stream")[1].body!.override as Record<string, unknown>).mode).toBe("MASK_ALL");
});

test("原文照送開對話框列出原文項目並以 RAW 送出", async () => {
  const unjudged = { ...blocked, reason_code: "MODEL_FLAGGED", highlights: [...blocked.highlights, { start: 10, end: 13, kind: "BLOCK", source: "UNJUDGED" }, { start: 0, end: 13, kind: "BLOCK", source: "HISTORY" }] };
  chatReplies = [unjudged, ok];
  install();
  await sendCloud();
  await userEvent.click(screen.getByRole("button", { name: "原文照送（憑證仍遮罩）" }));
  const dialog = screen.getByRole("dialog", { name: "確認送出" });
  expect(dialog).toHaveTextContent("以下標示會以原文送出：語意規則 1 處、規則（個資） 1 處、模型未判定 1 處");
  expect(dialog).toHaveTextContent("會遮罩的只有系統認得的憑證");
  expect(dialog).toHaveTextContent("先前輪次的高危內容也會以原文送出");
  await userEvent.click(within(dialog).getByRole("button", { name: "確認送出" }));
  await waitFor(() => expect(calls.filter((c) => c.url === "/v1/chat/stream")).toHaveLength(2));
  expect((calls.filter((c) => c.url === "/v1/chat/stream")[1].body!.override as Record<string, unknown>).mode).toBe("RAW");
});

test("標記改了未送時三按鈕停用", async () => {
  chatReplies = [blocked];
  install();
  const editor = await sendCloud();
  select(editor, 5, 8);
  await userEvent.click(within(screen.getByRole("toolbar", { name: "標記工具列" })).getByRole("button", { name: "遮罩" }));
  for (const name of ["自動替換為占位符後送出", "本機處理", "原文照送（憑證仍遮罩）"]) expect(screen.getByRole("button", { name })).toBeDisabled();
});

test("本機處理以分類模型重送且不帶覆寫", async () => {
  chatReplies = [blocked, { ...blocked, route: "LOCAL", answer: "本地回答", requested_provider: "ollama" }];
  install((url) => url === "/v1/settings" ? response({ high_risk_action: "BLOCK", high_risk_action_source: "RUNTIME", classifier_model: "qwen3:14b" }) : undefined);
  await sendCloud();
  await userEvent.click(screen.getByRole("button", { name: "本機處理" }));
  await waitFor(() => expect(calls.filter((c) => c.url === "/v1/chat/stream")).toHaveLength(2));
  const body = calls.filter((c) => c.url === "/v1/chat/stream")[1].body!;
  expect(body.target).toEqual({ provider: "ollama", model: "qwen3:14b" });
  expect(body.override).toBeUndefined();
});

test("已由本機回答或本機無法回答時停用本機處理", async () => {
  chatReplies = [{ ...blocked, route: "LOCAL", answer: "本地回答" }];
  install();
  await sendCloud();
  expect(screen.getByRole("button", { name: "本機處理" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "本機處理" })).toHaveAttribute("title", "已由本機回答");
});

test("本機無法回答時停用本機處理", async () => {
  chatReplies = [{ ...blocked, reason_code: "LOCAL_UNAVAILABLE" }];
  install();
  await sendCloud();
  expect(screen.getByRole("button", { name: "本機處理" })).toHaveAttribute("title", "本機模型目前無法回答");
});

test("紅黃綠的標註文字與線型 class", async () => {
  chatReplies = [blocked];
  install();
  const editor = await sendCloud();
  expect(editor.querySelector(".hl-block")).toHaveAttribute("title", "高危：可選替換後送出、本機處理或原文照送");
  expect(editor.querySelector(".hl-mask")).toHaveAttribute("title", "送出時以占位符遮罩");
  expect(editor.querySelector(".hl-allow")).toHaveAttribute("title", "放行");
  expect(screen.getByText(/紅色＝高危（被擋，可選擇怎麼送）、黃色＝遮罩後送出、綠色＝放行/)).toBeInTheDocument();
});

test("憑證類未輸入確認詞時停用", async () => {
  chatReplies = [{ ...blocked, reason_code: "CREDENTIAL", categories: ["CREDENTIAL"] }, ok];
  install();
  await sendCloud();
  await userEvent.click(screen.getByRole("button", { name: "自動替換為占位符後送出" }));
  const dialog = screen.getByRole("dialog", { name: "確認送出" });
  expect(dialog).toHaveTextContent("系統只能遮住它認得的憑證格式");
  const confirm = within(dialog).getByRole("button", { name: "確認送出" });
  expect(confirm).toBeDisabled();
  await userEvent.type(within(dialog).getByRole("textbox", { name: /確認詞/ }), "我確認送出憑證");
  expect(confirm).toBeEnabled();
  await userEvent.click(confirm);
  await waitFor(() => expect(calls.filter((c) => c.url === "/v1/chat/stream")).toHaveLength(2));
  expect((calls.filter((c) => c.url === "/v1/chat/stream")[1].body!.override as Record<string, unknown>).credential_phrase).toBe("我確認送出憑證");
});

test("名單無法讀取與整則紅色的固定文案", async () => {
  chatReplies = [{ ...blocked, reason_code: "RULES_UNAVAILABLE", categories: [], highlights: [{ start: 0, end: Array.from(MESSAGE).length, kind: "BLOCK", source: "RULES" }] }];
  install();
  await sendCloud();
  await userEvent.click(screen.getByRole("button", { name: "自動替換為占位符後送出" }));
  const dialog = screen.getByRole("dialog", { name: "確認送出" });
  expect(dialog).toHaveTextContent("名單無法讀取，這次不會套用你的遮罩名單與黑名單");
  expect(dialog).toHaveTextContent("整則將以占位符送出");
});

test("本地模型的結果不提供覆寫按鈕", async () => {
  chatReplies = [{ ...blocked, route: "LOCAL", answer: "本地回答", requested_provider: "ollama" }];
  install();
  await renderChat();
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), MESSAGE);
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await userEvent.click(await screen.findByRole("button", { name: "編輯風險" }));
  expect(screen.getByRole("dialog", { name: "編輯風險" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "原文照送（憑證仍遮罩）" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "自動替換為占位符後送出" })).not.toBeInTheDocument();
});

test("存成規則呼叫 /v1/rules", async () => {
  chatReplies = [blocked];
  install();
  const editor = await sendCloud();
  select(editor, 5, 8);
  await userEvent.click(within(screen.getByRole("toolbar", { name: "標記工具列" })).getByRole("button", { name: "標為高危" }));
  await userEvent.click(screen.getByRole("button", { name: "將「王小明」存成黑名單（紅，高危）" }));
  await waitFor(() => expect(calls.some((c) => c.url === "/v1/rules" && c.method === "POST")).toBe(true));
  expect(calls.find((c) => c.url === "/v1/rules")!.body).toEqual({ list: "deny", text: "王小明" });
  expect(await screen.findByText("已存成規則")).toBeInTheDocument();
});

test("設定頁名單列出、新增、刪除", async () => {
  const rule = { id: "a".repeat(32), list: "mask", text: "王小明", created_at: "2026-12-05T00:00:00Z" };
  let rules = [rule];
  install((url, init) => {
    if (url === "/v1/settings") return response({ high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:14b" });
    if (url === "/v1/keys") return response({ keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: false, last4: null, updated_at: null })) });
    if (url === "/v1/rules" && !init?.method) return response({ rules });
    if (url === "/v1/rules" && init?.method === "POST") {
      const created = { id: "b".repeat(32), ...JSON.parse(init.body as string), created_at: "2026-12-05T00:00:00Z" };
      rules = [...rules, created];
      return response(created, 201);
    }
    if (url.startsWith("/v1/rules/") && init?.method === "DELETE") { rules = rules.filter((r) => !url.endsWith(r.id)); return response(null, 204); }
    return undefined;
  });
  render(<SettingsPage />);
  const section = await screen.findByRole("region", { name: "出境名單" });
  expect(await within(section).findByText("王小明")).toBeInTheDocument();
  await userEvent.selectOptions(within(section).getByRole("combobox", { name: "名單" }), "deny");
  await userEvent.type(within(section).getByRole("textbox", { name: "字詞" }), "鳳凰計畫");
  await userEvent.click(within(section).getByRole("button", { name: "新增規則" }));
  expect(await within(section).findByText("鳳凰計畫")).toBeInTheDocument();
  expect(calls.find((c) => c.url === "/v1/rules" && c.method === "POST")!.body).toEqual({ list: "deny", text: "鳳凰計畫" });
  await userEvent.click(within(section).getByRole("button", { name: "刪除「王小明」" }));
  await waitFor(() => expect(within(section).queryByText("王小明")).not.toBeInTheDocument());
});

test("會話最後一輪可覆寫，使用新請求識別碼並帶 override", async () => {
  const cid = "00000000-0000-4000-8000-000000000001";
  const blockedId = "00000000-0000-4000-8000-0000000000aa";
  const target = { provider: "openai", model: "m1", reasoning_effort: null };
  const turn = (id: string, message: string, result: unknown, route = "BLOCK") => ({
    request_id: id, message, target, marks: [], status: "completed", result: { ...(result as object), route }, error_code: null,
    context: { included_turns: 0, omitted_turns: 0, input_characters: 20 }, created_at: "2026-12-05T00:00:00Z",
  });
  const row = { id: cid, title: "會話", target, revision: 1, created_at: "2026-12-05T00:00:00Z", updated_at: "2026-12-05T00:00:00Z", pending_request_id: null,
    turns: [turn("00000000-0000-4000-8000-0000000000a0", "先前本地", { ...blocked, answer: "本地", route: "LOCAL" }, "LOCAL"), turn(blockedId, MESSAGE, blocked)] };
  install((url, init) => {
    if (url === "/v1/conversations") return response({ conversations: [{ id: cid, title: row.title, target, revision: row.revision, created_at: row.created_at, updated_at: row.updated_at, pending_request_id: null }] });
    if (url === `/v1/conversations/${cid}/chat/stream`) {
      const body = JSON.parse(init!.body as string);
      return response({ conversation_id: cid, revision: 2, turn: { ...turn(body.request_id, body.message, ok, "CLOUD"), marks: body.marks ?? [] } });
    }
    if (url === `/v1/conversations/${cid}`) return response(row);
    return undefined;
  });
  render(<Conversations />);
  await userEvent.click(await screen.findByRole("button", { name: "編輯風險" }));
  await userEvent.click(screen.getByRole("button", { name: "原文照送（憑證仍遮罩）" }));
  const dialog = screen.getByRole("dialog", { name: "確認送出" });
  expect(dialog).toHaveTextContent("先前未出境的 1 輪不會一起送出");
  await userEvent.click(within(dialog).getByRole("button", { name: "確認送出" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/chat/stream"))).toBe(true));
  const body = calls.find((c) => c.url.endsWith("/chat/stream"))!.body!;
  expect(body.request_id).not.toBe(blockedId);
  expect(body.message).toBe(MESSAGE);
  expect(body.override).toEqual({ mode: "RAW", content_sha256: await contentDigest(MESSAGE, []), acknowledged_reason: "SEMANTIC_RULE", acknowledged_categories: ["CONTRACT"] });
});

test("會話送出前可標記，請求帶 marks", async () => {
  const cid = "00000000-0000-4000-8000-000000000002";
  const target = { provider: "openai", model: "m1", reasoning_effort: null };
  const row = { id: cid, title: "會話", target, revision: 0, created_at: "2026-12-05T00:00:00Z", updated_at: "2026-12-05T00:00:00Z", pending_request_id: null, turns: [] };
  install((url, init) => {
    if (url === "/v1/conversations") return response({ conversations: [{ id: cid, title: "會話", target, revision: 0, created_at: row.created_at, updated_at: row.updated_at, pending_request_id: null }] });
    if (url === `/v1/conversations/${cid}/chat/stream`) {
      const body = JSON.parse(init!.body as string);
      return response({ conversation_id: cid, revision: 1, turn: { request_id: body.request_id, message: body.message, target, marks: body.marks ?? [], status: "completed", result: ok, context: { included_turns: 0, omitted_turns: 0, input_characters: 20 }, error_code: null, created_at: row.created_at } });
    }
    if (url === `/v1/conversations/${cid}`) return response(row);
    return undefined;
  });
  render(<Conversations />);
  await screen.findByRole("option", { name: /m1/ });
  await userEvent.type(screen.getByLabelText("會話訊息"), "王小明請假");
  await userEvent.click(screen.getByRole("button", { name: "標記後送出" }));
  select(screen.getByLabelText("標記原文"), 0, 3);
  await userEvent.click(within(screen.getByRole("toolbar", { name: "標記工具列" })).getByRole("button", { name: "遮罩" }));
  await userEvent.click(screen.getByRole("button", { name: "送出會話訊息" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/chat/stream"))).toBe(true));
  expect(calls.find((c) => c.url.endsWith("/chat/stream"))!.body!.marks).toEqual([{ start: 0, end: 3, action: "MASK" }]);
});

test("原因碼被改寫為本地無法使用時，仍依 RULES 標示顯示名單警示", async () => {
  chatReplies = [{ ...blocked, reason_code: "LOCAL_UNAVAILABLE", categories: [], highlights: [{ start: 0, end: Array.from(MESSAGE).length, kind: "BLOCK", source: "RULES" }] }];
  install();
  await sendCloud();
  await userEvent.click(screen.getByRole("button", { name: "原文照送（憑證仍遮罩）" }));
  expect(screen.getByRole("dialog", { name: "確認送出" })).toHaveTextContent("名單無法讀取，這次不會套用你的遮罩名單與黑名單");
});

test("會話本機處理後把會話目標改回原雲端目標", async () => {
  const cid = "00000000-0000-4000-8000-000000000003";
  const cloud = { provider: "openai", model: "m1", reasoning_effort: null };
  const local = { provider: "ollama", model: "qwen3:14b", reasoning_effort: null };
  const turn = (id: string, message: string, result: unknown, target: unknown) => ({
    request_id: id, message, target, marks: [], status: "completed", result, error_code: null,
    context: { included_turns: 0, omitted_turns: 0, input_characters: 20 }, created_at: "2026-12-05T00:00:00Z",
  });
  const row = { id: cid, title: "會話", target: cloud as unknown, revision: 1, created_at: "2026-12-05T00:00:00Z", updated_at: "2026-12-05T00:00:00Z", pending_request_id: null,
    turns: [turn("00000000-0000-4000-8000-0000000000b0", MESSAGE, blocked, cloud)] as unknown[] };
  install((url, init) => {
    if (url === "/v1/settings") return response({ high_risk_action: "BLOCK", high_risk_action_source: "RUNTIME", classifier_model: "qwen3:14b" });
    if (url === "/v1/conversations") return response({ conversations: [{ id: cid, title: row.title, target: row.target, revision: row.revision, created_at: row.created_at, updated_at: row.updated_at, pending_request_id: null }] });
    if (url === `/v1/conversations/${cid}/chat/stream`) {
      const body = JSON.parse(init!.body as string);
      const done = turn(body.request_id, body.message, { ...blocked, route: "LOCAL", answer: "本地回答", requested_provider: "ollama" }, local);
      Object.assign(row, { target: local, revision: 2, turns: [...row.turns, done] });
      return response({ conversation_id: cid, revision: 2, turn: done });
    }
    if (url === `/v1/conversations/${cid}` && init?.method === "PATCH") {
      const body = JSON.parse(init.body as string);
      Object.assign(row, { target: body.target, revision: row.revision + 1 });
      return response(row);
    }
    if (url === `/v1/conversations/${cid}`) return response(row);
    return undefined;
  });
  render(<Conversations />);
  await userEvent.click(await screen.findByRole("button", { name: "編輯風險" }));
  await userEvent.click(screen.getByRole("button", { name: "本機處理" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  const sent = calls.find((c) => c.url.endsWith("/chat/stream"))!.body!;
  expect(sent.target).toEqual({ provider: "ollama", model: "qwen3:14b" });
  expect(sent.override).toBeUndefined();
  expect(calls.find((c) => c.method === "PATCH")!.body).toEqual({ expected_revision: 2, target: cloud });
});

test("歷史輪改色呼叫標記端點並顯示修改後的標記", async () => {
  const cid = "00000000-0000-4000-8000-000000000004";
  const rid = "00000000-0000-4000-8000-0000000000c0";
  const cloud = { provider: "openai", model: "m1", reasoning_effort: null };
  const sent = { ...ok, level: "SENSITIVE", route: "CLOUD_MASKED", answer: "答", highlights: [{ start: 5, end: 7, kind: "MASK", source: "RULE" }] };
  const turn = (id: string, extra: object = {}) => ({
    request_id: id, message: MESSAGE, target: cloud, marks: [], status: "completed", result: sent, error_code: null,
    context: { included_turns: 0, omitted_turns: 0, input_characters: 20 }, created_at: "2026-12-05T00:00:00Z", ...extra,
  });
  const row = { id: cid, title: "會話", target: cloud, revision: 2, created_at: "2026-12-05T00:00:00Z", updated_at: "2026-12-05T00:00:00Z", pending_request_id: null,
    turns: [turn(rid), turn("00000000-0000-4000-8000-0000000000c1")] };
  install((url, init) => {
    if (url === "/v1/conversations") return response({ conversations: [{ id: cid, title: row.title, target: cloud, revision: row.revision, created_at: row.created_at, updated_at: row.updated_at, pending_request_id: null }] });
    if (url === `/v1/conversations/${cid}/turns/${rid}/marks`) {
      const body = JSON.parse(init!.body as string);
      Object.assign(row, { revision: 3, turns: [turn(rid, { revised_marks: body.marks }), row.turns[1]] });
      return response(row);
    }
    if (url === `/v1/conversations/${cid}`) return response(row);
    return undefined;
  });
  render(<Conversations />);
  const [first] = await screen.findAllByRole("button", { name: "王小" });
  await userEvent.click(first);
  const card = screen.getByRole("dialog", { name: "「王小」標示詳情" });
  expect(card).toHaveTextContent("只影響之後送出的上下文，已送出的內容不會收回");
  await userEvent.click(within(card).getByRole("button", { name: "標為高危" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/marks"))).toBe(true));
  const patch = calls.find((c) => c.url.endsWith("/marks"))!;
  expect(patch.method).toBe("PATCH");
  expect(patch.body).toEqual({ expected_revision: 2, marks: [{ start: 5, end: 7, action: "BLOCK" }] });
  await waitFor(() => expect(screen.getAllByLabelText("標記原文")[0].querySelector(".hl-block")).toHaveTextContent("王小"));
});

test("覆寫重送失敗後，以一般送出重送同一原文不得沿用覆寫或其請求識別碼（edit-question 評審 M-1）", async () => {
  const cid = "00000000-0000-4000-8000-000000000004";
  const blockedId = "00000000-0000-4000-8000-0000000000bb";
  const target = { provider: "openai", model: "m1", reasoning_effort: null };
  const blockedTurn = { request_id: blockedId, message: MESSAGE, target, marks: [], status: "completed", result: { ...blocked, route: "BLOCK" }, error_code: null,
    context: { included_turns: 0, omitted_turns: 0, input_characters: 20 }, created_at: "2026-12-05T00:00:00Z" };
  const row = { id: cid, title: "會話", target, revision: 1, created_at: "2026-12-05T00:00:00Z", updated_at: "2026-12-05T00:00:00Z", pending_request_id: null, turns: [blockedTurn] };
  install((url) => {
    if (url === "/v1/conversations") return response({ conversations: [{ id: cid, title: row.title, target, revision: 1, created_at: row.created_at, updated_at: row.updated_at, pending_request_id: null }] });
    if (url === `/v1/conversations/${cid}/chat/stream`) return response({ code: "PROVIDER_ERROR" }, 502);
    if (url === `/v1/conversations/${cid}`) return response(row);
    return undefined;
  });
  render(<Conversations />);
  await screen.findByRole("option", { name: /m1/ });
  await userEvent.click(await screen.findByRole("button", { name: "編輯風險" }));
  await userEvent.click(screen.getByRole("button", { name: "原文照送（憑證仍遮罩）" }));
  await userEvent.click(within(screen.getByRole("dialog", { name: "確認送出" })).getByRole("button", { name: "確認送出" }));
  await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/chat/stream"))).toHaveLength(1));
  await userEvent.keyboard("{Escape}");
  await userEvent.click(screen.getByRole("button", { name: "編輯問題" }));
  expect(screen.getByLabelText("會話訊息")).toHaveValue(MESSAGE);
  await userEvent.click(screen.getByRole("button", { name: "送出會話訊息" }));
  await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/chat/stream"))).toHaveLength(2));
  const [first, second] = calls.filter((c) => c.url.endsWith("/chat/stream")).map((c) => c.body!);
  expect((first.override as Record<string, unknown>).mode).toBe("RAW");
  expect(second.override).toBeUndefined();
  expect(second.request_id).not.toBe(first.request_id);
});

test("無覆寫的一般送出失敗後，同文重送沿用同一請求識別碼（冪等重試不因 M-1 藥方失效）", async () => {
  const cid = "00000000-0000-4000-8000-000000000005";
  const target = { provider: "openai", model: "m1", reasoning_effort: null };
  const row = { id: cid, title: "會話", target, revision: 0, created_at: "2026-12-05T00:00:00Z", updated_at: "2026-12-05T00:00:00Z", pending_request_id: null, turns: [] };
  install((url) => {
    if (url === "/v1/conversations") return response({ conversations: [{ id: cid, title: "會話", target, revision: 0, created_at: row.created_at, updated_at: row.updated_at, pending_request_id: null }] });
    if (url === `/v1/conversations/${cid}/chat/stream`) return response({ code: "HISTORY_UNAVAILABLE" }, 503);
    if (url === `/v1/conversations/${cid}`) return response(row);
    return undefined;
  });
  render(<Conversations />);
  await screen.findByRole("option", { name: /m1/ });
  await userEvent.type(screen.getByLabelText("會話訊息"), "合成的一般問題");
  await userEvent.click(screen.getByRole("button", { name: "送出會話訊息" }));
  await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/chat/stream"))).toHaveLength(1));
  await waitFor(() => expect(screen.getByRole("button", { name: "送出會話訊息" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "送出會話訊息" }));
  await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/chat/stream"))).toHaveLength(2));
  const [first, second] = calls.filter((c) => c.url.endsWith("/chat/stream")).map((c) => c.body!);
  expect(second.request_id).toBe(first.request_id);
  expect(second.override).toBeUndefined();
});
