import { render, screen } from "@testing-library/react";
import { vi } from "vitest";
import SettingsPage from "./SettingsPage";

afterEach(() => vi.unstubAllGlobals());

test("金鑰庫失效時提供本機設定流程，不冒充已保存", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ code: "VAULT_UNAVAILABLE" }), { status: 503 })));
  const view = render(<SettingsPage />);
  expect(await screen.findByText(/先停止所有本機 gateway/)).toBeInTheDocument();
  expect(screen.getByText(/storage_ops init/)).toBeInTheDocument();
  expect(screen.queryByText(/^已設定/)).not.toBeInTheDocument();
  expect(view.container.textContent).not.toContain("sk-");
  expect(localStorage.length).toBe(0);
  expect(sessionStorage.length).toBe(0);
});
