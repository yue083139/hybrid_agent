// 捲整頁而非最後一則卡片：輸入框在紀錄下方，只對齊卡片底會讓輸入框留在視窗外；
// 等下一幀讓回答、思考區與來源清單排版完成後再量高度。
export function scrollPageToBottom(): void {
  requestAnimationFrame(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "smooth" }));
}
