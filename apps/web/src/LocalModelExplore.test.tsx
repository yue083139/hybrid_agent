import { render, screen, within } from "@testing-library/react";
import { LocalModelSelect } from "./LocalModelSelect";

// ollama-explore-link 決策 1、4：固定外連 Ollama 模型庫，新分頁、不送 Referer（M-215）。
// 兩頁共用 LocalModelSelect（App.tsx 臨時對話、Conversations.tsx 會話頁），測元件即涵蓋兩頁。
test("本機模型選單旁有開 Ollama 模型庫的連結與下載說明", () => {
  render(<LocalModelSelect label="模型 ID" form="f" value="qwen3:4b" disabled={false} onChange={() => {}} />);
  const link = screen.getByRole("link", { name: "探索其他模型" });
  expect(link.getAttribute("href")).toBe("https://ollama.com/search");
  expect(link.getAttribute("target")).toBe("_blank");
  expect(link.getAttribute("rel")?.split(" ").sort()).toEqual(["nofollow", "noopener", "noreferrer"]);
  const hint = within(link.parentElement!.parentElement!).getByText(/ollama pull/);
  expect(hint.textContent).toContain("雲端模型與僅向量化的模型不會出現在清單");
});
