import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import ChatResult from "./ChatResult";
import CustomInstructionsSection from "./CustomInstructions";
import { parseChat } from "./api";

// custom-instructions D11：設定區塊與回答提示；只用合成文字。
const TEXT = "合成指示：回答一律使用繁體中文。";
const response = (body: unknown, status = 200) => status === 204 ? new Response(null, { status }) : new Response(JSON.stringify(body), { status });
const verdict = (level: string, reason_code = "CLEAN") => ({ level, reason_code, categories: [], spans: [], highlights: [] });
const record = (extra: object = {}) => ({ text: TEXT, enabled: true, updated_at: "2026-12-09T00:00:00Z", verdict: verdict("SAFE"), ...extra });

function stub(get: Response, put?: (body: { text: string; enabled: boolean }) => Response) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url !== "/v1/custom-instructions") throw new Error(url);
    if (init?.method === "PUT") return put ? put(JSON.parse(String(init.body))) : response(record(JSON.parse(String(init.body))));
    if (init?.method === "DELETE") return response(null, 204);
    return get;
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
afterEach(() => { vi.unstubAllGlobals(); localStorage.clear(); sessionStorage.clear(); });
const storedText = () => [localStorage, sessionStorage].flatMap((s) => Object.keys(s).map((k) => s.getItem(k) ?? "")).join(" ");

test("未設定時可輸入並儲存，本體只含 text 與 enabled，判定以回應為準", async () => {
  const fetchMock = stub(response({ code: "INSTRUCTIONS_NOT_SET" }, 404), (body) => response(record({ ...body, verdict: verdict("SENSITIVE", "MASKED") })));
  render(<CustomInstructionsSection />);
  const box = await screen.findByLabelText("希望模型怎麼回答");
  expect(screen.queryByRole("alert")).toBeNull();
  await userEvent.type(box, TEXT);
  expect(screen.getByText(`${Array.from(TEXT).length}／1500`)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "儲存自訂指示" }));
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT")!;
  expect(JSON.parse(String(call[1]!.body))).toEqual({ text: TEXT, enabled: true });
  expect(await screen.findByText("判定：遮罩後附帶")).toBeInTheDocument();
  expect(storedText()).not.toContain("合成指示");
});

test.each([
  [verdict("SAFE"), true, "判定：會附帶"],
  [verdict("HIGH_RISK", "PROMPT_INJECTION"), true, "判定：不會附帶（雲端與本機回答皆不使用）：偵測到提示詞注入"],
  [null, true, "判定：尚未判定；下一則訊息送出時會先判定，未通過就不附帶"],
  [verdict("SAFE"), false, "判定：已停用，不會附帶"],
])("載入後顯示判定狀態 %#", async (v, enabled, expected) => {
  stub(response(record({ verdict: v, enabled })));
  render(<CustomInstructionsSection />);
  expect(await screen.findByText(expected)).toBeInTheDocument();
  expect(screen.getByLabelText("希望模型怎麼回答")).toHaveValue(TEXT);
});

test("超過 1500 字或只含空白不可儲存", async () => {
  stub(response({ code: "INSTRUCTIONS_NOT_SET" }, 404));
  render(<CustomInstructionsSection />);
  const box = await screen.findByLabelText("希望模型怎麼回答");
  await userEvent.type(box, "   ");
  expect(screen.getByRole("button", { name: "儲存自訂指示" })).toBeDisabled();
  await userEvent.clear(box);
  await userEvent.click(box);
  await userEvent.paste("字".repeat(1501));
  expect(screen.getByText("1501／1500")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "儲存自訂指示" })).toBeDisabled();
});

test("刪除後清空，且指示從不寫入瀏覽器儲存", async () => {
  stub(response(record()));
  render(<CustomInstructionsSection />);
  await screen.findByText("判定：會附帶");
  await userEvent.click(screen.getByRole("button", { name: "刪除自訂指示" }));
  expect(await screen.findByText("已刪除")).toBeInTheDocument();
  expect(screen.getByLabelText("希望模型怎麼回答")).toHaveValue("");
  expect(storedText()).not.toContain("合成指示");
});

test("讀取失敗顯示錯誤，不顯示編輯區", async () => {
  stub(response({ code: "VAULT_UNAVAILABLE" }, 503));
  render(<CustomInstructionsSection />);
  expect(await screen.findByRole("alert")).toHaveTextContent("金鑰庫目前無法使用");
  expect(screen.queryByLabelText("希望模型怎麼回答")).toBeNull();
});

const base = { answer: "合成回答", level: "SAFE", categories: [], spans: [], highlights: [], reason_code: "CLEAN", route: "CLOUD", requested_provider: "openai", sources: [] };

test.each([
  ["WITHHELD", "自訂指示這次未附帶"],
  ["APPLIED_MASKED", "自訂指示已遮罩後附帶"],
])("回答提示 %s", (status, text) => {
  render(<ChatResult message="合成問題" result={parseChat({ ...base, instructions_status: status })} />);
  expect(screen.getByText(new RegExp(text))).toBeInTheDocument();
});

test.each(["APPLIED", "NONE", undefined])("無需提示的狀態 %s", (status) => {
  render(<ChatResult message="合成問題" result={parseChat({ ...base, instructions_status: status })} />);
  expect(screen.queryByText(/自訂指示/)).toBeNull();
});

test("拒絕路由帶非 NONE 狀態違反契約", () => {
  expect(() => parseChat({ ...base, answer: null, level: "HIGH_RISK", reason_code: "MODEL_FLAGGED", route: "BLOCK", instructions_status: "WITHHELD" })).toThrow();
  expect(() => parseChat({ ...base, instructions_status: "BOGUS" })).toThrow();
});
