import { useEffect, useState } from "react";

// 等待第一段回覆前顯示經過秒數，讓使用者知道仍在處理（chat-shortcuts 決策 3）；第一個 delta 到達即由草稿取代（streaming-replies D7）。
export default function Elapsed() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);
  return seconds > 0 ? <span className="elapsed">（{seconds} 秒）</span> : null;
}
