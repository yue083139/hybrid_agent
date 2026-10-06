import { parseChat, REASONS } from "./api";

test("接受契約新增的本地語意規則原因，顯示繁中來源", () => {
  const result = parseChat({
    answer: null, level: "HIGH_RISK", categories: ["CONTRACT"], spans: [],
    reason_code: "SEMANTIC_RULE", route: "BLOCK", requested_provider: "openai", sources: [],
  });
  expect(result.reason_code).toBe("SEMANTIC_RULE");
  expect(REASONS[result.reason_code]).toBe("本地語意規則判定高危");
});
