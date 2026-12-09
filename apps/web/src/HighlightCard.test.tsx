import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { MarkEditor } from "./BlockReview";
import { SOURCE_NAMES } from "./HighlightCard";
import type { Highlight, Mark } from "./api";

const TEXT = "甲乙丙丁戊己庚";
const HIGHLIGHTS: Highlight[] = [
  { start: 0, end: 2, kind: "BLOCK", source: "MODEL_CHUNK" },
  { start: 3, end: 4, kind: "MASK", source: "RULE" },
  { start: 5, end: 7, kind: "ALLOW", source: "ALLOW_LIST" },
];
const posted: unknown[] = [];

beforeEach(() => {
  posted.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (_url: string, init?: RequestInit) => {
    const body = JSON.parse(init!.body as string);
    posted.push(body);
    return new Response(JSON.stringify({ id: "0".repeat(32), list: body.list, text: body.text, created_at: "2026-12-05T00:00:00Z" }), { status: 201 });
  }));
});
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

function editor(highlights = HIGHLIGHTS, onChange?: (marks: Mark[]) => void) {
  render(<MarkEditor text={TEXT} highlights={highlights} spans={[]} marks={[]} onChange={onChange} />);
  return screen.getByLabelText("標記原文");
}

test("懸停 300ms 才出現卡片，點擊固定", () => {
  vi.useFakeTimers();
  editor();
  const red = screen.getByRole("button", { name: "甲乙" });
  fireEvent.mouseEnter(red.parentElement!);
  act(() => { vi.advanceTimersByTime(299); });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  act(() => { vi.advanceTimersByTime(1); });
  expect(screen.getByRole("dialog", { name: "「甲乙」標示詳情" })).toBeInTheDocument();
  fireEvent.mouseLeave(red.parentElement!);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  fireEvent.click(red);
  fireEvent.mouseLeave(red.parentElement!);
  expect(screen.getByRole("dialog", { name: "「甲乙」標示詳情" })).toBeInTheDocument();
});

// edge-anchored-layout 決策 6：拖曳選取範圍時卡片會擋住標記工具列，按住左鍵期間一律不顯示。
test("按住左鍵經過標示不出現卡片；放開後再懸停才出現", () => {
  vi.useFakeTimers();
  editor();
  const red = screen.getByRole("button", { name: "甲乙" });
  fireEvent.mouseDown(document.body, { button: 0, buttons: 1 });
  fireEvent.mouseEnter(red.parentElement!, { buttons: 1 });
  act(() => { vi.advanceTimersByTime(1000); });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  fireEvent.mouseUp(document.body, { button: 0 });
  fireEvent.mouseLeave(red.parentElement!);
  fireEvent.mouseEnter(red.parentElement!, { buttons: 0 });
  act(() => { vi.advanceTimersByTime(300); });
  expect(screen.getByRole("dialog", { name: "「甲乙」標示詳情" })).toBeInTheDocument();
});

test("懸停計時中按下左鍵即取消；已開未固定的卡片按下左鍵即收起", () => {
  vi.useFakeTimers();
  editor();
  const red = screen.getByRole("button", { name: "甲乙" });
  fireEvent.mouseEnter(red.parentElement!, { buttons: 0 });
  act(() => { vi.advanceTimersByTime(200); });
  fireEvent.mouseDown(red, { button: 0, buttons: 1 });
  act(() => { vi.advanceTimersByTime(1000); });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  fireEvent.mouseUp(red, { button: 0 });
  fireEvent.mouseLeave(red.parentElement!);
  fireEvent.mouseEnter(red.parentElement!, { buttons: 0 });
  act(() => { vi.advanceTimersByTime(300); });
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  fireEvent.mouseDown(red, { button: 0, buttons: 1 });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("懸停打開未固定的卡片，按卡內按鈕仍生效（實作輪評審 B1 淨回歸負例）", () => {
  vi.useFakeTimers();
  const changed = vi.fn();
  editor(HIGHLIGHTS, changed);
  const red = screen.getByRole("button", { name: "甲乙" });
  fireEvent.mouseEnter(red.parentElement!, { buttons: 0 });
  act(() => { vi.advanceTimersByTime(300); });
  const allow = within(screen.getByRole("dialog", { name: "「甲乙」標示詳情" })).getByRole("button", { name: "改綠（放行）" });
  fireEvent.mouseDown(allow, { button: 0, buttons: 1 });
  fireEvent.mouseUp(allow, { button: 0 });
  fireEvent.click(allow);
  expect(changed).toHaveBeenCalled();
});

test("左鍵放開未送達（視窗外放開）後，無按鍵的懸停仍會開卡片", () => {
  vi.useFakeTimers();
  editor();
  const red = screen.getByRole("button", { name: "甲乙" });
  fireEvent.mouseDown(document.body, { button: 0, buttons: 1 });
  fireEvent.mouseEnter(red.parentElement!, { buttons: 0 });
  act(() => { vi.advanceTimersByTime(300); });
  expect(screen.getByRole("dialog", { name: "「甲乙」標示詳情" })).toBeInTheDocument();
});

test("在標示字詞上拖曳選出文字後放開，不固定卡片", () => {
  editor();
  const red = screen.getByRole("button", { name: "甲乙" });
  const range = document.createRange();
  range.selectNodeContents(red);
  window.getSelection()!.removeAllRanges();
  window.getSelection()!.addRange(range);
  fireEvent.click(red);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  window.getSelection()!.removeAllRanges();
  fireEvent.click(red);
  expect(screen.getByRole("dialog", { name: "「甲乙」標示詳情" })).toBeInTheDocument();
});

test("Tab 逐一走訪標示，Enter 開、Esc 關並還焦點", async () => {
  editor();
  await userEvent.tab();
  expect(screen.getByRole("button", { name: "甲乙" })).toHaveFocus();
  await userEvent.tab();
  expect(screen.getByRole("button", { name: "丁" })).toHaveFocus();
  await userEvent.tab();
  expect(screen.getByRole("button", { name: "己庚" })).toHaveFocus();
  await userEvent.tab({ shift: true });
  await userEvent.tab({ shift: true });
  await userEvent.keyboard("{Enter}");
  expect(screen.getByRole("dialog", { name: "「甲乙」標示詳情" })).toBeInTheDocument();
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "甲乙" })).toHaveFocus();
});

test("觸控裝置點一下開底部抽屜", async () => {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: query === "(pointer: coarse)", media: query, addEventListener() {}, removeEventListener() {} }));
  editor();
  await userEvent.click(screen.getByRole("button", { name: "甲乙" }));
  expect(screen.getByRole("dialog", { name: "「甲乙」標示詳情" })).toHaveClass("hl-drawer");
});

test("卡片顯示詞、顏色與來源名稱，按鈕帶觸控尺寸 class", async () => {
  editor();
  await userEvent.click(screen.getByRole("button", { name: "甲乙" }));
  const card = screen.getByRole("dialog", { name: "「甲乙」標示詳情" });
  // 標題不加「」，改以大字粗體呈現（edge-anchored-layout 決策 6）。
  const title = card.querySelector(".hl-card-word")!;
  expect(title.textContent).toBe("甲乙");
  expect(card).toHaveTextContent("高危：可選替換後送出、本機處理或原文照送");
  expect(card).toHaveTextContent("來源：本地模型判定");
  for (const button of within(card).getAllByRole("button")) expect(button).toHaveClass("hl-card-button");
});

test("來源名稱一一對應", () => {
  expect(SOURCE_NAMES.UNJUDGED).toBe("模型未判定");
  expect(SOURCE_NAMES.CREDENTIAL).toBe("憑證");
  expect(SOURCE_NAMES.MODEL_CHUNK).toBe("本地模型判定");
  expect(SOURCE_NAMES.DENY_LIST).toBe("黑名單");
});

test.each([["甲乙", "deny"], ["丁", "mask"], ["己庚", "allow"]])("「%s」存成規則預設跟顏色", async (word, list) => {
  editor();
  await userEvent.click(screen.getByRole("button", { name: word }));
  await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: /存成/ }));
  await waitFor(() => expect(posted).toEqual([{ list, text: word }]));
});

test("憑證不可改綠也不可存成白名單", async () => {
  editor([{ start: 0, end: 2, kind: "BLOCK", source: "CREDENTIAL" }], () => {});
  await userEvent.click(screen.getByRole("button", { name: "甲乙" }));
  const card = screen.getByRole("dialog");
  expect(card).toHaveTextContent("憑證不可放行");
  expect(within(card).getByRole("button", { name: "改綠（放行）" })).toBeDisabled();
  expect(within(card).getByRole("option", { name: "白名單（綠，放行）" })).toBeDisabled();
});

test("卡片改色寫回當則標記", async () => {
  const changed: Mark[][] = [];
  editor(HIGHLIGHTS, (marks) => changed.push(marks));
  await userEvent.click(screen.getByRole("button", { name: "丁" }));
  await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "標為高危" }));
  expect(changed).toEqual([[{ start: 3, end: 4, action: "BLOCK" }]]);
});
