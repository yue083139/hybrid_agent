import { loadPreferences } from "./uiPreferences";

const MARK = "（已回覆）";
let restore: (() => void) | null = null;

// 只在分頁不可見且使用者開啟偏好時提示；通知只帶固定字樣，不帶問題或回答，
// 免得內容落入作業系統通知中心（reply-notify 決策 2）。
export function notifyReplyDone(ok: boolean) {
  if (!loadPreferences().notifyDone || !document.hidden) return;
  if (!restore) {
    const original = document.title;
    document.title = MARK + original;
    const back = () => { if (!document.hidden) { document.title = original; document.removeEventListener("visibilitychange", back); restore = null; } };
    document.addEventListener("visibilitychange", back);
    restore = back;
  }
  try {
    if (typeof Notification === "function" && Notification.permission === "granted") {
      new Notification("hybrid_agent", { body: ok ? "回覆已完成" : "請求未完成，請回到頁面查看", tag: "hybrid-agent-reply" });
    }
  } catch { /* 部分瀏覽器（行動版）只允許 Service Worker 發通知；退回只改分頁標題。 */ }
}

export function notificationState(): "granted" | "denied" | "default" | "unsupported" {
  return typeof Notification === "function" ? Notification.permission : "unsupported";
}

export async function askNotificationPermission() {
  if (typeof Notification !== "function" || Notification.permission !== "default") return notificationState();
  try { return await Notification.requestPermission(); } catch { return notificationState(); }
}
