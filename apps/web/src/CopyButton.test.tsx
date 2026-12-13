import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import ChatResult from "./ChatResult";
import { parseChat } from "./api";

const local = { level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };

function stubClipboard(writeText: (text: string) => Promise<void>) {
  Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
}

test("複製回答只複製正文，不含思考與來源，並以狀態列告知", async () => {
  const user = userEvent.setup();
  const writeText = vi.fn(async () => {});
  stubClipboard(writeText);
  render(<ChatResult message="合成問題" result={parseChat({ ...local, answer: "合成正文\n第二行", thinking: "合成思考" })} />);
  await user.click(screen.getByRole("button", { name: "複製回答" }));
  expect(writeText).toHaveBeenCalledWith("合成正文\n第二行");
  expect(await screen.findByRole("status")).toHaveTextContent("已複製");
});

test("每個程式碼區塊各有複製鈕，只複製區塊內文字、不含圍欄與語言標籤", async () => {
  const user = userEvent.setup();
  const writeText = vi.fn(async () => {});
  stubClipboard(writeText);
  const answer = "說明\n```python\nprint(1)\n```\n中段\n```\nls -la\n```\n結尾";
  render(<ChatResult message="合成問題" result={parseChat({ ...local, answer })} />);
  const buttons = screen.getAllByRole("button", { name: /^複製程式碼/ });
  expect(buttons).toHaveLength(2);
  expect(buttons[0]).toHaveAccessibleName("複製程式碼（python）");
  await user.click(buttons[1]);
  expect(writeText).toHaveBeenLastCalledWith("ls -la");
  await user.click(buttons[0]);
  expect(writeText).toHaveBeenLastCalledWith("print(1)");
});

test("剪貼簿不可用或被拒時顯示失敗，不崩潰", async () => {
  const user = userEvent.setup();
  stubClipboard(async () => { throw new Error("denied"); });
  render(<ChatResult message="合成問題" result={parseChat({ ...local, answer: "合成正文" })} />);
  await user.click(screen.getByRole("button", { name: "複製回答" }));
  expect(await screen.findByRole("status")).toHaveTextContent("無法複製");
});

test("已複製提示數秒後消失", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    stubClipboard(async () => {});
    render(<ChatResult message="合成問題" result={parseChat({ ...local, answer: "合成正文" })} />);
    await user.click(screen.getByRole("button", { name: "複製回答" }));
    expect(await screen.findByRole("status")).toHaveTextContent("已複製");
    vi.advanceTimersByTime(2500);
    await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
  } finally { vi.useRealTimers(); }
});

test("拒絕或無回答時不顯示複製回答", () => {
  render(<ChatResult message="合成問題" result={parseChat({ ...local, answer: null, route: "BLOCK", level: "HIGH_RISK", reason_code: "CLASSIFIER_UNAVAILABLE", categories: ["NONE"] })} />);
  expect(screen.queryByRole("button", { name: "複製回答" })).toBeNull();
});
