// 串流測試共用：把事件切成任意段落的合成 SSE 本體（streaming-replies D7）。
export type Event = [name: string, data: unknown];
export const sseText = (events: Event[]) => events.map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`).join("");
export function sseResponse(source: string | Event[], cuts: number[] = [], hold?: Promise<void>): Response {
  const bytes = new TextEncoder().encode(typeof source === "string" ? source : sseText(source));
  const points = [0, ...cuts.filter((c) => c > 0 && c < bytes.length), bytes.length];
  const body = new ReadableStream<Uint8Array>({
    async start(controller) {
      for (let i = 0; i + 1 < points.length; i++) {
        controller.enqueue(bytes.slice(points[i], points[i + 1]));
        if (hold && i === 0) await hold;
      }
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-store" } });
}
// 送出第一段後停住、直到 abort 才以 AbortError 結束的串流，模擬上游仍在生成。
export function openStream(first: Event[], signal?: AbortSignal | null): Response {
  const head = new TextEncoder().encode(sseText(first));
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(head);
      signal?.addEventListener("abort", () => controller.error(new DOMException("aborted", "AbortError")));
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}
// 既有以 JSON 回應假造對話的測試改走串流端點：200 的 JSON 轉為單一 done 事件，其餘狀態原樣（200 之前的錯誤仍是 JSON）。
export async function streamed(source: Response | Promise<Response>): Promise<Response> {
  const res = await source;
  if (!res.ok) return res;
  return sseResponse([["done", await res.json()]]);
}
