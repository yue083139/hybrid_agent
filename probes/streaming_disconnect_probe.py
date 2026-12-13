"""串流回覆提案前探針：真 uvicorn 下用戶端中途斷線時，StreamingResponse 的產生器與背景生產者會怎樣。

只用合成資料、只連本機迴路；記錄倉外行為（Starlette／uvicorn 的斷線處理），不是驗收。
用法：cd services/gateway && uv run python ../../probes/streaming_disconnect_probe.py
"""

import asyncio
import importlib.metadata as metadata
import socket
import threading
import time

import httpx
import uvicorn
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

state: dict[str, object] = {}
app = FastAPI()


@app.post("/inline")
async def inline():
    """(a) 生成直接寫在回應產生器裡：斷線時產生器被怎麼處置、finally 裡的 await 能否完成。"""

    async def body():
        sent = 0
        try:
            for _ in range(200):
                await asyncio.sleep(0.02)
                sent += 1
                yield f"event: delta\ndata: {sent}\n\n"
            state["inline"] = "完成"
        except BaseException as exc:  # 探針要看到 CancelledError／GeneratorExit 本身
            state["inline"] = f"中斷：{type(exc).__name__} 已送={sent}"
            try:
                await asyncio.sleep(0.05)  # 模擬保存輪次的 I/O
                state["inline_finally_await"] = "完成"
            except BaseException as inner:
                state["inline_finally_await"] = f"失敗：{type(inner).__name__}"
            raise

    return StreamingResponse(body(), media_type="text/event-stream")


@app.post("/producer")
async def producer():
    """(b) 生成放在獨立工作，回應產生器只讀佇列；斷線時由產生器的 finally 發停止訊號。"""
    queue: asyncio.Queue = asyncio.Queue()
    stop = asyncio.Event()

    async def work():
        made = 0
        while not stop.is_set() and made < 200:
            await asyncio.sleep(0.02)
            made += 1
            await queue.put(made)
        await asyncio.sleep(0.05)  # 模擬保存輪次的 I/O；此工作不被 HTTP 層取消
        state["producer"] = f"{'停止' if stop.is_set() else '完成'} 已生成={made} 保存=完成"
        await queue.put(None)

    task = asyncio.create_task(work())
    state["producer_task"] = task

    async def body():
        try:
            while (item := await queue.get()) is not None:
                yield f"event: delta\ndata: {item}\n\n"
        finally:
            state["producer_body_finally"] = "執行"
            stop.set()

    return StreamingResponse(body(), media_type="text/event-stream")


@app.get("/state")
async def read_state():
    return {k: v for k, v in state.items() if isinstance(v, str)}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    base = f"http://127.0.0.1:{port}"
    versions = {k: metadata.version(k) for k in ("starlette", "fastapi", "uvicorn", "httpx")}
    print("[探針] 版本:", versions)
    with httpx.Client(base_url=base, trust_env=False) as client:
        for path in ("/inline", "/producer"):
            started = time.perf_counter()
            with client.stream("POST", path) as response:
                seen = 0
                for line in response.iter_lines():
                    if line.startswith("data:"):
                        seen += 1
                        if seen == 3:
                            break
            print(f"[探針] {path}: 用戶端讀到 {seen} 則後關閉連線，耗時 {time.perf_counter() - started:.2f}s")
        time.sleep(1.0)
        print("[探針] 斷線一秒後伺服器端狀態:", client.get("/state").json())
    server.should_exit = True
    thread.join(timeout=5)


if __name__ == "__main__":
    main()
