import { render, screen } from "@testing-library/react";
import indexHtml from "../index.html?raw";
import App from "./App";
import { BRAND_PATH } from "./BrandMark";
import brandSvg from "./assets/brand-mark.svg?raw";

// brand-mark 決策 2：選單列字標為品牌字形 SVG，不是文字（M-213）。
test("選單列字標為品牌字形 SVG，跟隨主題且不讀出", () => {
  render(<App />);
  const mark = document.querySelector(".brand-mark");
  expect(mark).not.toBeNull();
  expect(mark?.getAttribute("aria-hidden")).toBe("true");
  expect(mark?.textContent).toBe("");
  const path = mark?.querySelector("svg path");
  expect(path?.getAttribute("d")).toBe(BRAND_PATH);
  expect(path?.getAttribute("stroke")).toBe("currentColor");
  expect(screen.getByText("hybrid_agent")).toBeInTheDocument();
});

// brand-mark 決策 3、4：分頁圖示與字標同一路徑，經 Vite 打包供應（M-214）。
test("分頁圖示宣告為 src 內的 SVG，路徑與字標同一常數", () => {
  const link = new DOMParser().parseFromString(indexHtml, "text/html").querySelector('link[rel="icon"]');
  expect(link?.getAttribute("type")).toBe("image/svg+xml");
  expect(link?.getAttribute("href")).toBe("/src/assets/brand-mark.svg");
  const svg = new DOMParser().parseFromString(brandSvg, "image/svg+xml");
  expect(svg.querySelector("path")?.getAttribute("d")).toBe(BRAND_PATH);
});
