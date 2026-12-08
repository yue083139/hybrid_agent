import { parseChat, parseSettings, REASONS } from "./api";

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
