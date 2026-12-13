import type { Summary } from './conversationApi';

export type Group = { label: string; rows: Summary[] };
const LABELS = ['今天', '昨天', '過去 7 天', '過去 30 天', '更早'] as const;

// 依本機時區的日界分組；只讀 gateway 回傳的 updated_at，不推斷內容（chat-ergonomics 決策 4）。
export function groupByUpdated(rows: Summary[], now = new Date()): Group[] {
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const day = 86_400_000;
  const bucket = (iso: string) => {
    const t = Date.parse(iso);
    if (t >= start) return 0;
    if (t >= start - day) return 1;
    if (t >= start - 6 * day) return 2;
    if (t >= start - 29 * day) return 3;
    return 4;
  };
  const groups: Group[] = LABELS.map((label) => ({ label, rows: [] }));
  for (const row of rows) groups[bucket(row.updated_at)].rows.push(row);
  return groups.filter((group) => group.rows.length > 0);
}

// 標題比對不分大小寫、忽略前後空白；空查詢回全部。
export function filterByTitle(rows: Summary[], query: string): Summary[] {
  const q = query.trim().toLocaleLowerCase();
  return q ? rows.filter((row) => row.title.toLocaleLowerCase().includes(q)) : rows;
}
