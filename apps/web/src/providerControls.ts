import { useCallback, useEffect, useState } from "react";
import { errorText, jsonBody, parseProviderControls, request, type CloudProvider, type ProviderControls } from "./api";

// 讀不到或格式不合時一律視三家停用（provider-controls D7）；權威判斷仍在 gateway。
export const ALL_DISABLED: ProviderControls = { web_search: false, providers: { openai: false, gemini: false, anthropic: false } };
export const DISABLED_HINT = "此供應商已停用，請改選或到設定頁啟用";
export const UNAVAILABLE_HINT = "無法讀取供應商設定，雲端暫停";

export function useProviderControls(active = true) {
  const [controls, setControls] = useState<ProviderControls | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!active) return;
    let alive = true;
    void request("/v1/provider-controls").then(parseProviderControls).then((value) => { if (alive) setControls(value); })
      .catch(() => { if (alive) { setControls(ALL_DISABLED); setFailed(true); } });
    return () => { alive = false; };
  }, [active]);
  // 未載入完成也視為停用（不可送出、不載模型）；選單只在已知停用時標示，避免載入中閃爍。
  const enabled = useCallback((provider: "ollama" | CloudProvider) => provider === "ollama" || Boolean(controls?.providers[provider]), [controls]);
  const shownDisabled = useCallback((provider: CloudProvider) => controls !== null && !controls.providers[provider], [controls]);
  const save = useCallback(async (next: ProviderControls) => {
    try {
      const value = parseProviderControls(await request("/v1/provider-controls", jsonBody("PUT", next)));
      setControls(value); setFailed(false);
      return "";
    } catch (e) { return errorText(e); }
  }, []);
  return { controls, failed, enabled, shownDisabled, save };
}
