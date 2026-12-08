import { CATEGORIES, LEVELS, REASONS, type ChatResponse } from "./api";
import { MarkEditor, ReviewActions, type Review } from "./BlockReview";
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

export default function ChatResult({ message, result, review }: { message: string; result: ChatResponse; review?: Review }) {
  const [{ thinkingOpen }] = useUiPreferences();
  const route = result.route === "LOCAL" ? result.requested_provider === "ollama" ? "本地模型" : result.level === "HIGH_RISK" ? "高危降級・本地回答" : "本地回答"
    : { CLOUD: "送雲端", CLOUD_MASKED: "遮罩後送雲端", BLOCK: "已拒絕" }[result.route];
  return <>
    {review ? <ReviewActions message={message} result={result} review={review} />
      : <MarkEditor text={message} highlights={result.highlights} spans={result.spans} marks={[]} />}
    <div className="result-meta">
      <span className={`badge ${result.level.toLowerCase()}`}>{LEVELS[result.level]}</span>
      <span>{result.categories.filter((c) => c !== "NONE").map((c) => CATEGORIES[c]).join("、") || "無命中類別"}</span>
      <span>{route}</span>
    </div>
    <p className="reason">{REASONS[result.reason_code]}</p>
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
