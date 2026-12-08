import { parseChat, REASONS, request } from "./api";

test("接受契約新增的本地語意規則原因，顯示繁中來源", () => {
  const result = parseChat({
    answer: null, level: "HIGH_RISK", categories: ["CONTRACT"], spans: [],
    reason_code: "SEMANTIC_RULE", route: "BLOCK", requested_provider: "openai", sources: [],
  });
  expect(result.reason_code).toBe("SEMANTIC_RULE");
  expect(REASONS[result.reason_code]).toBe("本地語意規則判定高危");
});

test("HISTORY_LIMIT 文案同時指出單一會話已滿與總量已滿的出路，且不暗示重送即可", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ code: "HISTORY_LIMIT" }), { status: 429 })));
  await expect(request("/v1/conversations")).rejects.toThrow(
    "會話儲存已達上限：此會話已滿時請開新會話，在原會話重送無效；會話總數或儲存容量已滿時請刪除不需要的會話",
  );
  vi.unstubAllGlobals();
});
