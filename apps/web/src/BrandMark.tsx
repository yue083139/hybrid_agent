// brand-mark 決策 1、4：H 外框與共用橫槓的 A 尖頂；分頁圖示 assets/brand-mark.svg 須用同一路徑（測試比對）。
export const BRAND_PATH = "M9 7V25M23 7V25M9 18H23M9 18L16 8.5L23 18";

export function BrandMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg viewBox="0 0 32 32" focusable="false">
        <path d={BRAND_PATH} fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
}
