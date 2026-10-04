import { useState } from "react";

type Page = "chat" | "settings";

const PAGES: { id: Page; label: string }[] = [
  { id: "chat", label: "對話" },
  { id: "settings", label: "設定" },
];

// 對話與設定頁的內容依 contracts/openapi.yaml 撰寫；契約落地前只放殼層，不自行定義欄位
export default function App() {
  const [page, setPage] = useState<Page>("chat");
  return (
    <div>
      <nav aria-label="主選單">
        {PAGES.map((p) => (
          <button key={p.id} type="button" aria-pressed={page === p.id} onClick={() => setPage(p.id)}>
            {p.label}
          </button>
        ))}
      </nav>
      <main>
        <h1>{PAGES.find((p) => p.id === page)!.label}</h1>
        <p>待契約 contracts/openapi.yaml 落地後實作。</p>
      </main>
    </div>
  );
}
