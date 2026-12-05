import { CATEGORIES, LEVELS, REASONS, type ChatResponse, type Span } from "./api";

function MarkedText({ text, spans }: { text: string; spans: Span[] }) {
  const chars = Array.from(text);
  const ranges = spans.filter((s) => s.start < chars.length && s.end <= chars.length).sort((a, b) => a.start - b.start);
  const merged: { start: number; end: number }[] = [];
  for (const range of ranges) {
    const previous = merged.at(-1);
    if (previous && range.start <= previous.end) previous.end = Math.max(previous.end, range.end);
    else merged.push({ start: range.start, end: range.end });
  }
  let cursor = 0;
  const parts = merged.map((range) => {
    const before = chars.slice(cursor, range.start).join("");
    cursor = range.end;
    return <span key={range.start}>{before}<mark title="gateway 標示的敏感片段">{chars.slice(range.start, range.end).join("")}</mark></span>;
  });
  return <>{parts}{chars.slice(cursor).join("")}</>;
}

export default function ChatResult({ message, result }: { message: string; result: ChatResponse }) {
  const route = result.route === "LOCAL" ? result.requested_provider === "ollama" ? "本地模型" : result.level === "HIGH_RISK" ? "高危降級・本地回答" : "本地回答"
    : { CLOUD: "送雲端", CLOUD_MASKED: "遮罩後送雲端", BLOCK: "已拒絕" }[result.route];
  return <>
    <p className="message"><MarkedText text={message} spans={result.spans} /></p>
    <div className="result-meta">
      <span className={`badge ${result.level.toLowerCase()}`}>{LEVELS[result.level]}</span>
      <span>{result.categories.filter((c) => c !== "NONE").map((c) => CATEGORIES[c]).join("、") || "無命中類別"}</span>
      <span>{route}</span>
    </div>
    <p className="reason">{REASONS[result.reason_code]}</p>
    {result.thinking && <details className="thinking">
      <summary>思考過程</summary>
      <div className="thinking-body">{result.thinking}</div>
    </details>}
    {result.answer !== null && <div className="answer">{result.answer}</div>}
    {result.sources.length > 0 && <div className="sources">
      <p>來源</p>
      <ol>{result.sources.map((source) => <li key={source.url}>
        <a href={source.url} target="_blank" rel="noopener noreferrer nofollow">{source.title}</a>
      </li>)}</ol>
    </div>}
  </>;
}
