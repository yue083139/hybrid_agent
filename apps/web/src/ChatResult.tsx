import { CATEGORIES, LEVELS, REASONS, type ChatResponse, type Mark } from "./api";
import { MarkEditor, type Review } from "./BlockReview";
import RiskDialog from "./RiskDialog";
import type { ReactNode } from "react";
import { useUiPreferences } from "./uiPreferences";

const FENCE = /```([^\n]*)\n([\s\S]*?)```/g;

// 只切出三反引號區段，全程文字節點，不解析 HTML／Markdown；圍欄行的語言標籤照原字顯示（settings-preferences D5）。
function AnswerText({ text }: { text: string }) {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(FENCE)) {
    const start = match.index;
    if (start > last) parts.push(text.slice(last, start));
    if (match[1]) parts.push(<span className="code-label" key={`label-${start}`}>{match[1]}</span>);
    parts.push(<pre className="code-block" key={start}>{match[2].replace(/\n$/, "")}</pre>);
    last = start + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts}</>;
}

// history：已完成的歷史輪次可在卡片內改色，經標記端點持久化，只影響之後的上下文（override-three-choices UI4）。
export default function ChatResult({ message, result, review, history }: { message: string; result: ChatResponse; review?: Review; history?: { marks: Mark[]; onChange: (marks: Mark[]) => void } }) {
  const [{ thinkingOpen }] = useUiPreferences();
  const route = result.route === "LOCAL" ? result.requested_provider === "ollama" ? "本地模型" : result.level === "HIGH_RISK" ? "高危降級・本地回答" : "本地回答"
    : { CLOUD: "送雲端", CLOUD_MASKED: "遮罩後送雲端", BLOCK: "已拒絕" }[result.route];
  return <>
    {/* 帶編修參數的卡片只留唯讀標示與「編輯風險」，編修控制在彈窗內（workspace-sidebars 決策 5）。 */}
    {review ? <MarkEditor text={message} highlights={result.highlights} spans={result.spans} marks={review.judgedMarks} />
      : <MarkEditor text={message} highlights={result.highlights} spans={result.spans} marks={history?.marks ?? []} onRunChange={history?.onChange} history={Boolean(history)} />}
    <div className="result-meta">
      <span className={`badge ${result.level.toLowerCase()}`}>{LEVELS[result.level]}</span>
      <span>{result.categories.filter((c) => c !== "NONE").map((c) => CATEGORIES[c]).join("、") || "無命中類別"}</span>
      <span>{route}</span>
    </div>
    <p className="reason">{REASONS[result.reason_code]}</p>
    {review && <RiskDialog message={message} result={result} review={review} />}
    {result.instructions_status === "WITHHELD" && <p className="notice" role="note">自訂指示這次未附帶（判定未通過或無法判定），雲端與本機回答都未使用；可到「設定 → 自訂指示」查看判定。</p>}
    {result.instructions_status === "APPLIED_MASKED" && <p className="notice" role="note">自訂指示已遮罩後附帶。</p>}
    {result.thinking && <details className="thinking" open={thinkingOpen}>
      <summary>思考過程</summary>
      <div className="thinking-body">{result.thinking}</div>
    </details>}
    {result.answer !== null && <div className="answer"><AnswerText text={result.answer} /></div>}
    {result.sources.length > 0 && <div className="sources">
      <p>來源</p>
      <ol>{result.sources.map((source) => <li key={source.url}>
        <a href={source.url} target="_blank" rel="noopener noreferrer nofollow">{source.title}</a>
      </li>)}</ol>
    </div>}
  </>;
}
