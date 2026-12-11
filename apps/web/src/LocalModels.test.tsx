import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { spawnSync } from "node:child_process";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";

// test-setup 以固定清單替身取代 useLocalModels；本檔驗真實讀取、失敗與重新載入（local-model-picker D5，M-197）。
vi.unmock("./localModels");

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const cid = "00000000-0000-4000-8000-000000000001";
const row = { id: cid, title: "既有會話", target: { provider: "ollama", model: "saved-model", reasoning_effort: null }, revision: 0, created_at: "2026-12-09T00:00:00Z", updated_at: "2026-12-09T00:00:00Z", pending_request_id: null, turns: [] };
const LIST = { models: [{ id: "qwen3:1.7b", parameter_size: "2.0B" }, { id: "twil-8b:q3_k_m", parameter_size: null }] };

let reply: () => Promise<Response>;
beforeEach(() => {
  reply = async () => json(LIST);
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/v1/local-models") return reply();
    if (url === "/v1/conversations") return json({ conversations: [{ ...row, turns: undefined }] });
    if (url.startsWith(`/v1/conversations/${cid}`)) return json(row);
    return json({ keys: [] });
  }));
});
afterEach(() => vi.unstubAllGlobals());

const listCalls = () => vi.mocked(fetch).mock.calls.filter(([url]) => url === "/v1/local-models").length;
const optionTexts = (select: HTMLElement) => within(select).getAllByRole("option").map((o) => o.textContent);

test("臨時對話：Ollama 模型為下拉、選項等於 gateway 清單，目前值不在清單仍列出", async () => {
  await renderChat();
  const select = screen.getByRole("combobox", { name: "模型 ID" });
  expect(screen.queryByRole("textbox", { name: "模型 ID" })).not.toBeInTheDocument();
  await within(select).findByRole("option", { name: "qwen3:1.7b（2.0B）" });
  expect(optionTexts(select)).toEqual(["qwen3:4b（不在本機清單）", "qwen3:1.7b（2.0B）", "twil-8b:q3_k_m"]);
  await userEvent.selectOptions(select, "twil-8b:q3_k_m");
  expect(select).toHaveValue("twil-8b:q3_k_m");
  expect(screen.getByText(/目前目標：Ollama（本地）・twil-8b:q3_k_m/)).toBeInTheDocument();
});

test("會話頁：已存目標不在清單時照列並保留值，無文字框", async () => {
  render(<App />);
  const select = await screen.findByRole("combobox", { name: "會話模型 ID" });
  await within(select).findByRole("option", { name: "twil-8b:q3_k_m" });
  expect(select).toHaveValue("saved-model");
  expect(optionTexts(select)[0]).toBe("saved-model（不在本機清單）");
  expect(screen.queryByRole("textbox", { name: "會話模型 ID" })).not.toBeInTheDocument();
});

test("載入中只含目前值；讀取失敗顯示錯誤與重新載入，重新載入後恢復", async () => {
  let release!: (r: Response) => void;
  reply = () => new Promise((resolve) => { release = resolve; });
  await renderChat();
  const select = screen.getByRole("combobox", { name: "模型 ID" });
  expect(screen.getByRole("status", { name: "" })).toHaveTextContent("讀取本機模型中…");
  expect(optionTexts(select)).toEqual(["qwen3:4b"]);
  release(json({ code: "LOCAL_MODELS_UNAVAILABLE" }, 503));
  expect(await screen.findByRole("alert")).toHaveTextContent("無法讀取本機模型清單");
  expect(optionTexts(select)).toEqual(["qwen3:4b"]);
  expect(select).toHaveValue("qwen3:4b");
  reply = async () => json(LIST);
  const before = listCalls();
  await userEvent.click(screen.getByRole("button", { name: "重新載入本機模型" }));
  await within(select).findByRole("option", { name: "twil-8b:q3_k_m" });
  expect(listCalls()).toBe(before + 1);
  expect(screen.queryByText("無法讀取本機模型清單")).not.toBeInTheDocument();
});

test("清單形狀不符視同讀取失敗，不把未驗證項目放進選單", async () => {
  reply = async () => json({ models: [{ id: "bad/name", parameter_size: null }] });
  await renderChat();
  expect(await screen.findByRole("alert")).toHaveTextContent("無法讀取本機模型清單");
  expect(optionTexts(screen.getByRole("combobox", { name: "模型 ID" }))).toEqual(["qwen3:4b"]);
});

test("介面不直連 Ollama（D5 證偽）", () => {
  const port = ["114", "34"].join("");
  const run = spawnSync("git", ["grep", "-n", "--untracked", "-e", port, "-e", ["api", "tags"].join("/"), "--", "apps/web/src", ":!*.test.*"], { cwd: "../..", encoding: "utf-8" });
  // git grep 零命中時退出碼為 1；2 以上是指令本身失敗，不可當綠。
  expect([run.status, run.stdout]).toEqual([1, ""]);
});
