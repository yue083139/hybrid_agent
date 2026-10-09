import "@testing-library/jest-dom/vitest";

// 模型偏好會跨掛載保存；各測試仍須從獨立的瀏覽器儲存開始。
beforeEach(() => localStorage.clear());
