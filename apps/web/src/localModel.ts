import { useSyncExternalStore } from "react";
import { parseSettings, request } from "./api";

// workspace-sidebars 決策 3：本地回答預設模型跟隨 make dev 選定的分類模型。
// 兩頁共用同一讀取點，整頁只請求一次；讀取失敗不自動重試（重新整理才重讀），回退原寫死值。
export const FALLBACK_LOCAL_MODEL = "qwen3:4b";

type State = { model: string; ready: boolean };
let state: State = { model: FALLBACK_LOCAL_MODEL, ready: false };
let started = false;
const listeners = new Set<() => void>();

function start() {
  if (started) return;
  started = true;
  void request("/v1/settings").then(parseSettings)
    .then((settings) => settings.classifier_model, () => FALLBACK_LOCAL_MODEL)
    .then((model) => { state = { model, ready: true }; listeners.forEach((listener) => listener()); });
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  start();
  return () => { listeners.delete(listener); };
}

export function useClassifierModel(): State {
  return useSyncExternalStore(subscribe, () => state);
}

// 只供測試：模擬重新整理頁面。
export function resetClassifierModel() {
  state = { model: FALLBACK_LOCAL_MODEL, ready: false };
  started = false;
}
