import { useEffect, useState } from "react";

// 等待時顯示經過秒數：gateway 不串流，只能讓使用者知道仍在處理（chat-shortcuts 決策 3）。
export default function Elapsed() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);
  return seconds > 0 ? <span className="elapsed">（{seconds} 秒）</span> : null;
}
