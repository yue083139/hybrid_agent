"""串流回覆：釋出緩衝、SSE 編碼、生成工作與停止訊號（streaming-replies D2、D3、D5）。"""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable

from fastapi.responses import StreamingResponse

from hybrid_gateway.rules import restore

# 原文尾端可能是對照表內占位符的開頭：〔、〔遮、〔遮罩、〔遮罩_、〔遮罩_12…
PLACEHOLDER_TAIL = re.compile(r"〔(遮(罩(_[0-9]*)?)?)?$")


class StreamFailure(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class ReleaseBuffer:
    """扣住「可能是占位符開頭」與「可能是金鑰開頭」的最長尾段，其餘還原後釋出。

    金鑰一旦出現在已釋出原文與尾段的串接中即失敗；扣住的尾段在停止時丟棄，不保存（D3、D6）。
    """

    def __init__(self, mapping: dict[str, str], secret: str | None):
        self.mapping = mapping
        self.secret = secret or None
        self.released_raw = ""
        self.pending = ""
        self.released_text = ""

    @property
    def pending_length(self) -> int:
        return len(self.pending)

    def _check(self):
        if self.secret is None:
            return
        # 只需看已釋出原文末端 len(secret)-1 字：更早的部分不可能與尾段組成金鑰。
        window = self.released_raw[-(len(self.secret) - 1) :] if len(self.secret) > 1 else ""
        if self.secret in window + self.pending:
            raise StreamFailure("PROVIDER_ERROR")

    def _hold(self) -> int:
        tail = PLACEHOLDER_TAIL.search(self.pending)
        hold = len(self.pending) - tail.start() if tail else 0
        if self.secret is not None:
            for size in range(min(len(self.secret) - 1, len(self.pending)), hold, -1):
                if self.pending.endswith(self.secret[:size]):
                    hold = size
                    break
        return hold

    def _release(self, size: int) -> str:
        raw, self.pending = self.pending[:size], self.pending[size:]
        self.released_raw += raw
        text = restore(raw, self.mapping)
        self.released_text += text
        return text

    def feed(self, chunk: str) -> str:
        self.pending += chunk
        self._check()
        return self._release(len(self.pending) - self._hold())

    def finish(self, full: str) -> str:
        """上游完成物件的全文須等於逐段串接；不等即視為上游錯誤，不釋出尾段。"""
        if full != self.released_raw + self.pending:
            raise StreamFailure("PROVIDER_ERROR")
        self._check()
        return self._release(len(self.pending))


def encode(name: str, data: dict) -> bytes:
    # data 為單行 JSON（json.dumps 不輸出換行），符合 D2 的事件文法。
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n".encode()


Sink = Callable[[str], Awaitable[None]]
Work = Callable[[Sink, asyncio.Event], Awaitable[tuple[str, dict]]]


def generation_response(app, work: Work) -> StreamingResponse:
    """生成跑在獨立工作，HTTP 產生器只讀佇列：斷線時產生器被取消，生成工作只收到停止訊號，
    其保存的 await 不會被 CancelledError 打斷（探針 P1、D5）。"""
    queue: asyncio.Queue[tuple[str, dict]] = asyncio.Queue()
    stop = asyncio.Event()

    async def sink(text: str):
        await queue.put(("delta", {"text": text}))

    async def runner():
        try:
            terminal = await work(sink, stop)
        except Exception:
            # 生成工作自己處理已知失敗；未預期的例外不帶細節，照上游錯誤結束串流。
            terminal = ("error", {"code": "PROVIDER_ERROR"})
        await queue.put(terminal)

    task = asyncio.create_task(runner())
    app.state.generations.add(task)
    task.add_done_callback(app.state.generations.discard)

    async def body():
        try:
            while True:
                name, data = await queue.get()
                yield encode(name, data)
                if name != "delta":
                    return
        finally:
            stop.set()

    return StreamingResponse(body(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


def done_only(data: dict) -> StreamingResponse:
    """冪等重放：已有結果的請求只送 done，不起生成工作（D1）。"""

    async def body():
        yield encode("done", data)

    return StreamingResponse(body(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


async def until_stopped(operation: Awaitable, stop: asyncio.Event):
    """跑上游；停止訊號先到即取消上游並回 (False, None)，否則回 (True, 結果)。上游例外原樣拋出。"""
    task = asyncio.ensure_future(operation)
    waiter = asyncio.create_task(stop.wait())
    try:
        done, _ = await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
        if task in done:
            return True, task.result()
        return False, None
    finally:
        for pending in (task, waiter):
            pending.cancel()
        await asyncio.gather(task, waiter, return_exceptions=True)
