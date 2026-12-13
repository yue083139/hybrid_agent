"""串流回覆提案前探針：make dev 的 Vite 代理是否逐段轉送 SSE，且用戶端中斷時把斷線傳到後端。

後端是合成 SSE（uvicorn，只連迴路）；前端代理用本倉 apps/web/vite.config.ts 原樣設定。
記錄倉外行為（Vite 代理），不是驗收。
用法：cd services/gateway && uv run python ../../probes/streaming_vite_proxy_probe.py
（需 apps/web/node_modules 已安裝；Vite 固定 5173 埠，須空著）
"""

import asyncio
import os
import signal
import pathlib
import socket
import subprocess
import threading
import time

import httpx
import uvicorn
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

ROOT = pathlib.Path(__file__).resolve().parents[1]
state: dict[str, str] = {}
app = FastAPI()


@app.post("/v1/probe-stream")
async def stream():
    stop = asyncio.Event()
    queue: asyncio.Queue = asyncio.Queue()

    async def work():
        made = 0
        while not stop.is_set() and made < 100:
            await asyncio.sleep(0.1)
            made += 1
            await queue.put(made)
        state["後端生產者"] = f"{'收到停止' if stop.is_set() else '跑完'} 已生成={made}"
        await queue.put(None)

    asyncio.create_task(work())

    async def body():
        try:
            while (item := await queue.get()) is not None:
                yield f"event: delta\ndata: {item}\n\n"
        finally:
            stop.set()

    return StreamingResponse(body(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@app.get("/v1/probe-state")
async def read_state():
    return state


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.01)
    vite = subprocess.Popen(
        ["npx", "vite", "--logLevel", "error"],
        cwd=ROOT / "apps/web",
        env={**os.environ, "HYBRID_DEV_GATEWAY_PORT": str(port)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,  # npx 會再起 node 子程序；結束時整組停掉，避免殘留佔住 5173
    )
    try:
        with httpx.Client(base_url="http://127.0.0.1:5173", trust_env=False, timeout=10) as client:
            for _ in range(100):
                try:
                    client.get("/v1/probe-state")
                    break
                except httpx.TransportError:
                    time.sleep(0.2)
            started = time.perf_counter()
            arrivals = []
            with client.stream("POST", "/v1/probe-stream", headers={"Host": "127.0.0.1:5173"}) as response:
                print("[探針] 經 Vite 代理 status:", response.status_code, "content-type:", response.headers.get("content-type"))
                for line in response.iter_lines():
                    if line.startswith("data:"):
                        arrivals.append(round(time.perf_counter() - started, 2))
                        if len(arrivals) == 5:
                            break
            print("[探針] 前五則抵達秒數（後端每 0.1 秒一則；逐段轉送應約 0.1、0.2…）:", arrivals)
            time.sleep(1.0)
            print("[探針] 用戶端中斷一秒後後端狀態:", client.get("/v1/probe-state").json())
    finally:
        os.killpg(vite.pid, signal.SIGTERM)
        vite.wait(timeout=10)
        server.should_exit = True


if __name__ == "__main__":
    main()
