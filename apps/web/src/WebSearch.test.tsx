import { render, screen } from "@testing-library/react";
import ChatResult from "./ChatResult";
import { parseChat } from "./api";

const base = { answer: "合成回答", level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "CLOUD", requested_provider: "anthropic" };
const sources = [{ url: "https://example.com/a", title: "甲來源" }, { url: "https://example.org/b?q=1", title: "乙來源" }];

test("雲端來源以新分頁外連與純文字標題呈現", () => {
  render(<ChatResult message="合成問題" result={parseChat({ ...base, sources })} />);
  const links = screen.getAllByRole("link");
  expect(links.map((a) => a.getAttribute("href"))).toEqual(sources.map((s) => s.url));
  expect(links.map((a) => a.textContent)).toEqual(["甲來源", "乙來源"]);
  for (const link of links) {
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer nofollow");
  }
  expect(screen.getByText("來源")).toBeInTheDocument();
});

test("標題中的標記以純文字呈現", () => {
  const { container } = render(<ChatResult message="合成問題" result={parseChat({ ...base, sources: [{ url: "https://example.com/a", title: "<img src=x onerror=alert(1)>" }] })} />);
  expect(container.querySelector("img")).toBeNull();
  expect(screen.getByRole("link").textContent).toBe("<img src=x onerror=alert(1)>");
});

test("空來源不顯示來源區塊", () => {
  render(<ChatResult message="合成問題" result={parseChat({ ...base, sources: [] })} />);
  expect(screen.queryByText("來源")).toBeNull();
  expect(screen.queryAllByRole("link")).toHaveLength(0);
});

test.each([
  ["缺少欄位", undefined],
  ["非陣列", "https://example.com"],
  ["javascript 網址", [{ url: "javascript:alert(1)", title: "壞" }]],
  ["http 網址", [{ url: "http://example.com/a", title: "壞" }]],
  ["空主機名", [{ url: "https:///x", title: "壞" }]],
  ["主機名只有查詢串", [{ url: "https://?q", title: "壞" }]],
  ["含空白", [{ url: "https://example.com/a b", title: "壞" }]],
  ["標題非字串", [{ url: "https://example.com/a", title: 1 }]],
  ["空標題", [{ url: "https://example.com/a", title: "" }]],
  ["多餘欄位", [{ url: "https://example.com/a", title: "甲", extra: 1 }]],
  ["超過二十筆", Array.from({ length: 21 }, (_, i) => ({ url: `https://example.com/${i}`, title: "甲" }))],
])("來源%s時整則視為無效回應", (_, value) => {
  const body = value === undefined ? base : { ...base, sources: value };
  expect(() => parseChat(body)).toThrow("回應格式不符契約");
});

test("本地或拒絕路由帶來源時視為無效回應", () => {
  expect(() => parseChat({ ...base, route: "BLOCK", answer: null, sources })).toThrow("回應格式不符契約");
  expect(() => parseChat({ ...base, route: "LOCAL", sources })).toThrow("回應格式不符契約");
});
