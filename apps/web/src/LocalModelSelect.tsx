import { useLocalModels } from "./localModels";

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
    <button type="button" className="secondary" disabled={!models && !failed} onClick={reload}>重新載入本機模型</button>
  </>;
}
