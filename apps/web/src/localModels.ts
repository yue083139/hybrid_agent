import { useCallback, useEffect, useState } from "react";
import { parseLocalModels, request, type LocalModel } from "./api";

// local-model-picker D5：清單只是選項來源；送出時仍由 gateway 逐則檢查，介面不做判定。
export type LocalModels = { models: LocalModel[] | null; failed: boolean; reload: () => void };
type Result = { round: number; models: LocalModel[] | null; failed: boolean };

export function useLocalModels(): LocalModels {
  const [round, setRound] = useState(0);
  const [result, setResult] = useState<Result>({ round: -1, models: null, failed: false });
  const reload = useCallback(() => setRound((value) => value + 1), []);
  useEffect(() => {
    let live = true;
    request("/v1/local-models").then(parseLocalModels).then(
      (models) => { if (live) setResult({ round, models, failed: false }); },
      () => { if (live) setResult({ round, models: null, failed: true }); },
    );
    return () => { live = false; };
  }, [round]);
  // 重新載入期間回到載入中，舊結果不沿用。
  const current = result.round === round ? result : { models: null, failed: false };
  return { models: current.models, failed: current.failed, reload };
}
