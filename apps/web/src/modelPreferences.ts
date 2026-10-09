import type { CloudProvider } from "./api";

const key = (provider: CloudProvider) => `hybrid-agent.model.${provider}`;

export function savedModel(provider: CloudProvider): string {
  try {
    const id = localStorage.getItem(key(provider));
    return id && /^[A-Za-z0-9._:-]{1,128}$/.test(id) ? id : "";
  } catch {
    return "";
  }
}

export function saveModel(provider: CloudProvider, id: string): void {
  try {
    if (id) localStorage.setItem(key(provider), id);
    else localStorage.removeItem(key(provider));
  } catch {
    // 瀏覽器禁止儲存時，手選仍在本分頁生效。
  }
}
