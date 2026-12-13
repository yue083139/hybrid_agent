// brand-mark 決策 1、4：HA 連字（H 左直筆＋A 兩斜筆，橫槓一筆貫穿）；分頁圖示 assets/brand-mark.svg 須用同一路徑（測試比對）。
export const BRAND_PATH = "M6 7V25M13 25L19.5 7L26 25M6 17H23.1";

export function BrandMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg viewBox="0 0 32 32" focusable="false">
        <path d={BRAND_PATH} fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
}
