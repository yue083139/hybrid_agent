import { useEffect, useRef, useState } from "react";
import type { ChatResponse } from "./api";
import { ReviewActions, type Review } from "./BlockReview";

const INNER = '[role="dialog"][aria-label="確認送出"]';

// workspace-sidebars 決策 5：編修控制整組移入外層彈窗，卡片只留唯讀標示與按鈕。
// 關閉以 hidden 保留掛載，重開時未送出的標記與片語仍在；任一路徑送出後重新掛載即重置。
// ReviewActions 的請求本體不動：這裡只在呼叫原處理函式前關窗。
export default function RiskDialog({ message, result, review }: { message: string; result: ChatResponse; review: Review }) {
  const [open, setOpen] = useState(false);
  const [round, setRound] = useState(0);
  const button = useRef<HTMLButtonElement>(null);
  const closer = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open) closer.current?.focus(); }, [open]);
  function close() {
    setOpen(false);
    button.current?.focus();
  }
  function submitted() {
    close();
    setRound((n) => n + 1);
  }
  const wrapped: Review = {
    ...review,
    onResend: (marks, override) => { submitted(); return review.onResend(marks, override); },
    onLocal: review.onLocal && (() => { submitted(); return review.onLocal?.(); }),
  };
  // 內層「確認送出」自己處理 Esc 並停止冒泡；能冒泡到 document 的 Esc 代表焦點不在內層
  // （如剛按下開啟內層的按鈕，或內層關閉後焦點落到 body）：內層開著就轉交內層，否則關外層。
  useEffect(() => {
    if (!open) return;
    function keydown(event: globalThis.KeyboardEvent) {
      if (event.key !== "Escape") return;
      const inner = dialog.current?.querySelector<HTMLElement>(INNER);
      if (inner) inner.dispatchEvent(new globalThis.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      else { setOpen(false); button.current?.focus(); }
    }
    document.addEventListener("keydown", keydown);
    return () => document.removeEventListener("keydown", keydown);
  }, [open]);
  return <>
    <button ref={button} type="button" className="secondary" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(true)}>編輯風險</button>
    <div className="risk-dialog-backdrop" hidden={!open}>
      <div role="dialog" aria-modal="true" aria-label="編輯風險" className="panel risk-dialog" ref={dialog}>
        <div className="risk-dialog-head"><h2>編輯風險</h2><button ref={closer} type="button" className="secondary" onClick={close}>關閉</button></div>
        <ReviewActions key={round} message={message} result={result} review={wrapped} />
      </div>
    </div>
  </>;
}
