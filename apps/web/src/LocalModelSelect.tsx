import { useLocalModels } from "./localModels";

// ollama-explore-link 決策 1、4：寫死常數，不取自 gateway 或使用者輸入；新分頁開、不送 Referer。
const OLLAMA_LIBRARY = "https://ollama.com/search";

type Props = { label: string; form: string; value: string; disabled: boolean; onChange: (model: string) => void };

// 目前值不在清單仍列為第一項，避免跟隨分類模型或已存會話的目標被靜默改掉（local-model-picker D5）。
export function LocalModelSelect({ label, form, value, disabled, onChange }: Props) {
  const { models, failed, reload } = useLocalModels();
  const listed = models?.some((item) => item.id === value) ?? false;
  return <>
    <label>{label}<select form={form} value={value} required disabled={disabled} onChange={(e) => onChange(e.target.value)}>
      {!listed && value && <option value={value}>{value}{models ? "（不在本機清單）" : ""}</option>}
      {models?.map((item) => <option key={item.id} value={item.id}>{item.id}{item.parameter_size ? `（${item.parameter_size}）` : ""}</option>)}
    </select></label>
    {!models && !failed && <p role="status">讀取本機模型中…</p>}
    {failed && <p role="alert">無法讀取本機模型清單</p>}
    <div className="local-model-actions">
      <button type="button" className="secondary" disabled={!models && !failed} onClick={reload}>重新載入本機模型</button>
      <a href={OLLAMA_LIBRARY} target="_blank" rel="noopener noreferrer nofollow">探索其他模型</a>
      <p className="muted">在 Ollama 程式內下載，或執行 ollama pull 模型名稱；下載後按「重新載入本機模型」。雲端模型與僅向量化的模型不會出現在清單。</p>
    </div>
  </>;
}
