import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { parseChat, type Mark, type Override } from "./api";
import ChatResult from "./ChatResult";
import { CREDENTIAL_PHRASE } from "./BlockReview";

// workspace-sidebars 決策 5（M-184）：編修控制只在彈窗內；Esc 先內後外；重開保留；送出後關閉。
const MESSAGE = "請看合約與王小明的簡介內容";
const raw = {
  answer: null, level: "HIGH_RISK", categories: ["CONTRACT"], spans: [], route: "BLOCK", requested_provider: "openai", sources: [], reason_code: "SEMANTIC_RULE",
  highlights: [{ start: 2, end: 4, kind: "BLOCK", source: "SEMANTIC" }, { start: 5, end: 7, kind: "MASK", source: "RULE" }],
};
const blocked = parseChat(raw);
const credential = parseChat({ ...raw, reason_code: "CREDENTIAL", categories: ["CREDENTIAL"] });
const answered = parseChat({ answer: "雲端回答", level: "SENSITIVE", categories: ["PII"], spans: [], route: "CLOUD_MASKED", requested_provider: "openai", sources: [], reason_code: "CLEAN", highlights: [{ start: 5, end: 7, kind: "MASK", source: "RULE" }] });
const CONTROLS = ["自動替換為占位符後送出", "本機處理", "原文照送（憑證仍遮罩）", "依標記重新送出"];

function setup(result = blocked) {
  const onResend = vi.fn<(marks: Mark[], override?: Override) => void>();
  const onLocal = vi.fn();
  render(<ChatResult message={MESSAGE} result={result} review={{ judgedMarks: [], onResend, onLocal }} />);
  return { onResend, onLocal };
}
const outer = () => screen.getByRole("dialog", { name: "編輯風險" });
const openButton = () => screen.getByRole("button", { name: "編輯風險" });

function select(editor: HTMLElement, start: number, end: number) {
  const range = document.createRange();
  const node = editor.querySelector(`[data-start="${start}"]`)!.firstChild!;
  range.setStart(node, 0);
  range.setEnd(node, end - start);
  window.getSelection()!.removeAllRanges();
  window.getSelection()!.addRange(range);
  fireEvent.mouseUp(editor);
}

test.each([["被擋", blocked], ["一般回答", answered]])("%s未開彈窗時卡片只有唯讀標示、等級與編輯按鈕", async (_name, result) => {
  const { container } = render(<ChatResult message={MESSAGE} result={result} review={{ judgedMarks: [], onResend: vi.fn() }} />);
  for (const name of CONTROLS) expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
  expect(screen.queryByRole("toolbar", { name: "標記工具列" })).not.toBeInTheDocument();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(container.querySelector(".badge")).toBeInTheDocument();
  expect(openButton()).toHaveAttribute("aria-expanded", "false");
  // 卡片上的原文唯讀：選取不出現標記工具列。
  const card = container.querySelector<HTMLElement>('.message[aria-label="標記原文"]')!;
  expect(card).not.toHaveClass("markable");
  select(card, 0, 2);
  expect(screen.queryByRole("toolbar", { name: "標記工具列" })).not.toBeInTheDocument();
  await userEvent.click(openButton());
  expect(outer()).toHaveAttribute("aria-modal", "true");
  expect(within(outer()).getByRole("button", { name: "依標記重新送出" })).toBeInTheDocument();
});

test("Esc 先關內層、外層與片語保留；再按 Esc 關外層、焦點回按鈕；重開保留標記與片語", async () => {
  setup(credential);
  await userEvent.click(openButton());
  await userEvent.click(within(outer()).getByRole("button", { name: "自動替換為占位符後送出" }));
  const inner = screen.getByRole("dialog", { name: "確認送出" });
  expect(inner).not.toHaveAttribute("aria-modal");
  await userEvent.type(within(inner).getByRole("textbox", { name: /確認詞/ }), "我確認");
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog", { name: "確認送出" })).not.toBeInTheDocument();
  expect(outer()).toBeVisible();
  await userEvent.click(within(outer()).getByRole("button", { name: "自動替換為占位符後送出" }));
  expect(within(screen.getByRole("dialog", { name: "確認送出" })).getByRole("textbox", { name: /確認詞/ })).toHaveValue("我確認");
  // 焦點不在內層時按 Esc 仍只關內層。
  within(outer()).getByRole("button", { name: "關閉" }).focus();
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog", { name: "確認送出" })).not.toBeInTheDocument();
  expect(outer()).toBeVisible();
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog", { name: "編輯風險" })).not.toBeInTheDocument();
  expect(openButton()).toHaveFocus();
  expect(openButton()).toHaveAttribute("aria-expanded", "false");
  await userEvent.click(openButton());
  await userEvent.click(within(outer()).getByRole("button", { name: "自動替換為占位符後送出" }));
  expect(within(screen.getByRole("dialog", { name: "確認送出" })).getByRole("textbox", { name: /確認詞/ })).toHaveValue("我確認");
});

test("關閉外層後重開保留未送出的標記", async () => {
  setup();
  await userEvent.click(openButton());
  select(within(outer()).getByLabelText("標記原文"), 7, 9);
  await userEvent.click(within(screen.getByRole("toolbar", { name: "標記工具列" })).getByRole("button", { name: "放行" }));
  await userEvent.click(within(outer()).getByRole("button", { name: "關閉" }));
  expect(openButton()).toHaveFocus();
  await userEvent.click(openButton());
  expect(within(outer()).getByRole("list", { name: "你的標記" })).toHaveTextContent("明的");
  expect(within(outer()).getByRole("button", { name: "依標記重新送出" })).toBeEnabled();
});

test("彈窗內確認送出：本體與改版前相同、送出後關閉並重置", async () => {
  const { onResend } = setup(credential);
  await userEvent.click(openButton());
  await userEvent.click(within(outer()).getByRole("button", { name: "原文照送（憑證仍遮罩）" }));
  const inner = screen.getByRole("dialog", { name: "確認送出" });
  await userEvent.type(within(inner).getByRole("textbox", { name: /確認詞/ }), CREDENTIAL_PHRASE);
  await userEvent.click(within(inner).getByRole("button", { name: "確認送出" }));
  await waitFor(() => expect(onResend).toHaveBeenCalledTimes(1));
  const [marks, override] = onResend.mock.calls[0];
  expect(marks).toEqual([]);
  expect(override).toMatchObject({ mode: "RAW", acknowledged_reason: "CREDENTIAL", acknowledged_categories: ["CREDENTIAL"], credential_phrase: CREDENTIAL_PHRASE });
  expect(screen.queryByRole("dialog", { name: "編輯風險" })).not.toBeInTheDocument();
  await userEvent.click(openButton());
  await userEvent.click(within(outer()).getByRole("button", { name: "原文照送（憑證仍遮罩）" }));
  expect(within(screen.getByRole("dialog", { name: "確認送出" })).getByRole("textbox", { name: /確認詞/ })).toHaveValue("");
});

test("彈窗內選本機處理：呼叫原處理函式且彈窗關閉", async () => {
  const { onLocal, onResend } = setup();
  await userEvent.click(openButton());
  await userEvent.click(within(outer()).getByRole("button", { name: "本機處理" }));
  expect(onLocal).toHaveBeenCalledTimes(1);
  expect(onResend).not.toHaveBeenCalled();
  expect(screen.queryByRole("dialog", { name: "編輯風險" })).not.toBeInTheDocument();
});
