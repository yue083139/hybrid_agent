import { useEffect, useRef, useState } from "react";

// 只寫系統剪貼簿，不經 gateway、不寫任何儲存；複製的是畫面上已還原的文字，等同使用者自行選取複製。
export function useCopy(): [string, (text: string) => void] {
  const [notice, setNotice] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  function show(text: string) {
    clearTimeout(timer.current);
    setNotice(text);
    timer.current = setTimeout(() => setNotice(""), 2000);
  }
  function copy(text: string) {
    let pending: Promise<void>;
    try { pending = navigator.clipboard.writeText(text); } catch { pending = Promise.reject(new Error("clipboard")); }
    pending.then(() => show("已複製"), () => show("無法複製，請手動選取"));
  }
  return [notice, copy];
}
