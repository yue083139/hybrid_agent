import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";

test("預設顯示對話頁，可切換到設定頁", async () => {
  render(<App />);
  expect(screen.getByRole("heading", { name: "對話" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  expect(screen.getByRole("heading", { name: "設定" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "設定" })).toHaveAttribute("aria-pressed", "true");
});
