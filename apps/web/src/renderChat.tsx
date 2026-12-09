import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";

// 進站預設為會話頁（workspace-sidebars 決策 8）；以臨時對話為起點的測試一律經此進入。
// 進站會多一次 GET /v1/conversations：各檔的假 fetch 須依路徑回應，計數只數目標路徑。
export async function renderChat() {
  const view = render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  return view;
}
