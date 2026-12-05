import { fireEvent, render, screen } from "@testing-library/react";
import ChatResult from "./ChatResult";
import { parseChat } from "./api";

const local = { answer: "合成正文", level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };

test("本地思考以預設收合的「思考過程」呈現在正文上方", () => {
  const { container } = render(<ChatResult message="合成問題" result={parseChat({ ...local, thinking: "合成思考內容" })} />);
  const details = container.querySelector("details.thinking") as HTMLDetailsElement;
  expect(details).not.toBeNull();
  expect(details.open).toBe(false);
  expect(screen.getByText("思考過程").tagName).toBe("SUMMARY");
  const answer = container.querySelector(".answer")!;
  expect(details.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(answer.textContent).toBe("合成正文");
  fireEvent.click(screen.getByText("思考過程"));
  expect(details.open).toBe(true);
  expect(details.textContent).toContain("合成思考內容");
});

test("沒有思考時不顯示區塊", () => {
  for (const extra of [{}, { thinking: null }]) {
    const { container, unmount } = render(<ChatResult message="合成問題" result={parseChat({ ...local, ...extra })} />);
    expect(container.querySelector("details.thinking")).toBeNull();
    unmount();
  }
});

test("思考內容以純文字呈現，不解析 HTML", () => {
  const { container } = render(<ChatResult message="合成問題" result={parseChat({ ...local, thinking: "<img src=x onerror=alert(1)>" })} />);
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelector("details.thinking")!.textContent).toContain("<img src=x onerror=alert(1)>");
});

test("非本地路由帶思考或思考型別錯誤視為無效回應", () => {
  const cloud = { ...local, route: "CLOUD", requested_provider: "openai" };
  expect(() => parseChat({ ...cloud, thinking: "合成思考" })).toThrow();
  expect(() => parseChat({ ...local, thinking: 123 })).toThrow();
  expect(parseChat({ ...cloud, thinking: null }).thinking).toBeNull();
});
