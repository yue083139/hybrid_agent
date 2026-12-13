import { ApiError, parseChat, parseSettings, REASONS, request, streamRequest } from "./api";
import { sseResponse, sseText, type Event } from "./streamTestUtils";

test("接受契約新增的本地語意規則原因，顯示繁中來源", () => {
  const result = parseChat({
    answer: null, level: "HIGH_RISK", categories: ["CONTRACT"], spans: [],
    reason_code: "SEMANTIC_RULE", route: "BLOCK", requested_provider: "openai", sources: [],
  });
  expect(result.reason_code).toBe("SEMANTIC_RULE");
  expect(REASONS[result.reason_code]).toBe("本地語意規則判定高危");
});

test("parseSettings 要求 high_risk_action_source 且只收列舉值", () => {
  const ok = { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:4b" };
  expect(parseSettings(ok)).toEqual(ok);
  expect(() => parseSettings({ high_risk_action: "LOCAL", classifier_model: "qwen3:4b" })).toThrow();
  expect(() => parseSettings({ ...ok, high_risk_action_source: "USER" })).toThrow();
  expect(() => parseSettings({ ...ok, high_risk_action: "ALLOW" })).toThrow();
});

test("HISTORY_LIMIT 文案同時指出單一會話已滿與總量已滿的出路，且不暗示重送即可", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ code: "HISTORY_LIMIT" }), { status: 429 })));
  await expect(request("/v1/conversations")).rejects.toThrow(
    "會話儲存已達上限：此會話已滿時請開新會話繼續；會話總數或儲存容量已滿時請刪除不需要的會話",
  );
  vi.unstubAllGlobals();
});

// streaming-replies D7：SSE 解析器

const done = { answer: "你好世界", level: "SAFE", categories: ["NONE"], spans: [], reason_code: "CLEAN", route: "CLOUD", requested_provider: "openai", sources: [] };
const events: Event[] = [["delta", { text: "你好" }], ["delta", { text: "世界" }], ["done", done]];

async function collect(response: Response) {
  vi.stubGlobal("fetch", vi.fn(async () => response));
  const seen: string[] = [];
  try {
    const result = await streamRequest("/v1/chat/stream", { method: "POST" }, (text) => seen.push(text));
    return { result, seen };
  } finally { vi.unstubAllGlobals(); }
}

test("任意切段（含切在多位元組字元與空行中間）事件序列不變", async () => {
  const size = new TextEncoder().encode(sseText(events)).length;
  for (let a = 1; a < size; a += 3) {
    for (const b of [a + 1, a + 7, size - 1]) {
      const { result, seen } = await collect(sseResponse(events, [a, b]));
      expect(seen.join("")).toBe("你好世界");
      expect(result).toEqual(done);
    }
  }
});

test("逐位元組切段也正確", async () => {
  const size = new TextEncoder().encode(sseText(events)).length;
  const { result, seen } = await collect(sseResponse(events, Array.from({ length: size }, (_, i) => i)));
  expect(seen).toEqual(["你好", "世界"]);
  expect(result).toEqual(done);
});

test.each([
  ["done 之後還有事件", sseText([...events, ["delta", { text: "多" }]])],
  ["缺終止事件", sseText(events.slice(0, 2))],
  ["非 JSON data", "event: delta\ndata: {壞\n\n"],
  ["未知事件名", sseText([["progress", { text: "x" }], ["done", done]])],
  ["終止事件後半截", sseText(events).slice(0, -1)],
])("嚴格解析：%s ⇒ 拋錯且文案為生成結果未知", async (_, body) => {
  await expect(collect(sseResponse(body))).rejects.toThrow("生成結果未知；不會自動重送，請明確以新請求重試");
});

test("error 事件以錯誤碼文案拋出；LOCAL_UNAVAILABLE 有專屬文案", async () => {
  await expect(collect(sseResponse([["delta", { text: "半" }], ["error", { code: "LOCAL_UNAVAILABLE" }]]))).rejects.toThrow("本機模型中途沒有回應，回答未保存");
  await expect(collect(sseResponse([["error", { code: "PROVIDER_ERROR" }]]))).rejects.toBeInstanceOf(ApiError);
});

test("200 之前的 JSON 錯誤走既有文案，不當串流解析", async () => {
  const response = new Response(JSON.stringify({ code: "PROVIDER_DISABLED" }), { status: 409, headers: { "Content-Type": "application/json" } });
  await expect(collect(response)).rejects.toThrow("此供應商已停用，請改選或到設定頁啟用");
});

test("200 但非 text/event-stream 拒收", async () => {
  const response = new Response(JSON.stringify(done), { status: 200, headers: { "Content-Type": "application/json" } });
  await expect(collect(response)).rejects.toBeInstanceOf(ApiError);
});

test("parseChat 接受 stopped=true 且拒絕違反不變量者", () => {
  expect(parseChat({ ...done, stopped: true }).stopped).toBe(true);
  expect(parseChat(done).stopped).toBeUndefined();
  expect(() => parseChat({ ...done, route: "BLOCK", answer: null, stopped: true })).toThrow();
  expect(() => parseChat({ ...done, stopped: false })).toThrow();
  expect(() => parseChat({ ...done, stopped: true, sources: [{ url: "https://example.com/", title: "合成" }] })).toThrow();
});
