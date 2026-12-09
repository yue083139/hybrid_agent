import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import DataControls from "./DataControls";

// history-data-controls：設定頁資料控制（保留期限、刪除全部、匯出），畫面以伺服器回應為準。
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const retention = (days: number | null, revision = 0, status = "ok", compacted = true) => ({
  retention_days: days, revision, last_sweep: { status, at: status === "never" ? null : "2026-12-09T00:00:00+00:00", deleted: 0, compacted },
});
const exported = { format: "hybrid_agent.history-export", version: 1, mode: "masked", exported_at: "2026-12-09T00:00:00+00:00", conversations: [] };

function stub(handlers: Record<string, (init?: RequestInit) => Response>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url}`;
    const handler = handlers[key];
    if (!handler) throw new Error(`unexpected ${key}`);
    return handler(init);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
const calls = (fetchMock: ReturnType<typeof stub>, key: string) =>
  fetchMock.mock.calls.filter(([url, init]) => `${init?.method ?? "GET"} ${url}` === key);

let createObjectURL: ReturnType<typeof vi.fn>;
beforeEach(() => {
  localStorage.clear();
  createObjectURL = vi.fn(() => "blob:synthetic");
  Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() });
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

test("保留期限預設顯示不限；縮短須確認並帶 acknowledge_deletion", async () => {
  const fetchMock = stub({
    "GET /v1/conversations/retention": () => response(retention(null)),
    "PUT /v1/conversations/retention": (init) => response(retention(JSON.parse(String(init!.body)).retention_days, 1)),
  });
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  render(<DataControls />);
  const select = await screen.findByLabelText("會話保留期限");
  expect(select).toHaveValue("none");
  await userEvent.selectOptions(select, "30");
  await userEvent.click(screen.getByRole("button", { name: "儲存保留期限" }));
  expect(confirm).toHaveBeenCalledTimes(1);
  expect(String(confirm.mock.calls[0][0])).toContain("超過 30 天");
  expect(calls(fetchMock, "PUT /v1/conversations/retention")).toHaveLength(0);
  await userEvent.click(screen.getByRole("button", { name: "儲存保留期限" }));
  const [, init] = calls(fetchMock, "PUT /v1/conversations/retention")[0];
  expect(JSON.parse(String(init!.body))).toEqual({ retention_days: 30, expected_revision: 0, acknowledge_deletion: true });
  expect(await screen.findByText("已儲存")).toBeInTheDocument();
});

test("放寬期限不需確認", async () => {
  const fetchMock = stub({
    "GET /v1/conversations/retention": () => response(retention(30, 2)),
    "PUT /v1/conversations/retention": (init) => response(retention(JSON.parse(String(init!.body)).retention_days, 3)),
  });
  const confirm = vi.spyOn(window, "confirm");
  render(<DataControls />);
  await userEvent.selectOptions(await screen.findByLabelText("會話保留期限"), "none");
  await userEvent.click(screen.getByRole("button", { name: "儲存保留期限" }));
  await screen.findByText("已儲存");
  expect(confirm).not.toHaveBeenCalled();
  expect(JSON.parse(String(calls(fetchMock, "PUT /v1/conversations/retention")[0][1]!.body))).toEqual({ retention_days: null, expected_revision: 2 });
});

test("上次清掃失敗以警示呈現", async () => {
  stub({ "GET /v1/conversations/retention": () => response(retention(90, 1, "failed", false)) });
  render(<DataControls />);
  expect(await screen.findByText(/上次清掃失敗/)).toHaveAttribute("role", "alert");
});

test("刪除全部未輸入確認字時不可送出", async () => {
  const fetchMock = stub({ "GET /v1/conversations/retention": () => response(retention(null)) });
  render(<DataControls />);
  await userEvent.click(await screen.findByRole("button", { name: "刪除全部會話…" }));
  const dialog = screen.getByRole("group", { name: "刪除全部會話" });
  expect(within(dialog).getByText(/進行中的雲端呼叫無法撤回/)).toBeInTheDocument();
  expect(within(dialog).getByText(/金鑰.*不受影響/)).toBeInTheDocument();
  const button = within(dialog).getByRole("button", { name: "確認刪除全部" });
  expect(button).toBeDisabled();
  await userEvent.type(within(dialog).getByLabelText("輸入「刪除全部」以確認"), "刪除");
  expect(button).toBeDisabled();
  expect(calls(fetchMock, "POST /v1/conversations/purge")).toHaveLength(0);
});

test("刪除全部送固定確認字；有殘留時不顯示完全清除", async () => {
  const fetchMock = stub({
    "GET /v1/conversations/retention": () => response(retention(null)),
    "POST /v1/conversations/purge": () => response({ deleted: 3, compacted: false, backups: "failed" }),
  });
  render(<DataControls />);
  await userEvent.click(await screen.findByRole("button", { name: "刪除全部會話…" }));
  const dialog = screen.getByRole("group", { name: "刪除全部會話" });
  await userEvent.type(within(dialog).getByLabelText("輸入「刪除全部」以確認"), "刪除全部");
  await userEvent.click(within(dialog).getByRole("button", { name: "確認刪除全部" }));
  const [, init] = calls(fetchMock, "POST /v1/conversations/purge")[0];
  expect(JSON.parse(String(init!.body))).toEqual({ confirmation: "DELETE_ALL_CONVERSATIONS" });
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("已刪除 3 個會話");
  expect(alert).toHaveTextContent("殘留");
  expect(screen.queryByText(/已完全清除/)).toBeNull();
});

test("刪除全部完全成功時明示", async () => {
  stub({
    "GET /v1/conversations/retention": () => response(retention(null)),
    "POST /v1/conversations/purge": () => response({ deleted: 2, compacted: true, backups: "none" }),
  });
  render(<DataControls />);
  await userEvent.click(await screen.findByRole("button", { name: "刪除全部會話…" }));
  const dialog = screen.getByRole("group", { name: "刪除全部會話" });
  await userEvent.type(within(dialog).getByLabelText("輸入「刪除全部」以確認"), "刪除全部");
  await userEvent.click(within(dialog).getByRole("button", { name: "確認刪除全部" }));
  expect(await screen.findByRole("status")).toHaveTextContent("已刪除 2 個會話，已完全清除");
});

test("匯出預設遮罩版並說明不含助手回答，以 Blob 下載且不寫瀏覽器儲存", async () => {
  const fetchMock = stub({
    "GET /v1/conversations/retention": () => response(retention(null)),
    "POST /v1/conversations/export": () => response(exported),
  });
  render(<DataControls />);
  const masked = await screen.findByRole("radio", { name: /遮罩版/ });
  expect(masked).toBeChecked();
  expect(screen.getByText(/不含助手回答/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "匯出全部會話" }));
  await waitFor(() => expect(createObjectURL).toHaveBeenCalledTimes(1));
  expect(JSON.parse(String(calls(fetchMock, "POST /v1/conversations/export")[0][1]!.body))).toEqual({ mode: "masked" });
  expect(localStorage.length).toBe(0);
});

test("選含原文版但取消確認則不送出", async () => {
  const fetchMock = stub({ "GET /v1/conversations/retention": () => response(retention(null)) });
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  render(<DataControls />);
  await userEvent.click(await screen.findByRole("radio", { name: /含原文/ }));
  await userEvent.click(screen.getByRole("button", { name: "匯出全部會話" }));
  expect(String(confirm.mock.calls[0][0])).toContain("未加密明文");
  expect(calls(fetchMock, "POST /v1/conversations/export")).toHaveLength(0);
});

test("含原文版確認後帶 confirm_plaintext", async () => {
  const fetchMock = stub({
    "GET /v1/conversations/retention": () => response(retention(null)),
    "POST /v1/conversations/export": () => response({ ...exported, mode: "original" }),
  });
  vi.spyOn(window, "confirm").mockReturnValue(true);
  render(<DataControls />);
  await userEvent.click(await screen.findByRole("radio", { name: /含原文/ }));
  await userEvent.click(screen.getByRole("button", { name: "匯出全部會話" }));
  await waitFor(() => expect(createObjectURL).toHaveBeenCalledTimes(1));
  expect(JSON.parse(String(calls(fetchMock, "POST /v1/conversations/export")[0][1]!.body))).toEqual({ mode: "original", confirm_plaintext: true });
});
