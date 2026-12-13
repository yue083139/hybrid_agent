"""串流回覆提案前探針 P4：pydantic exclude_if 能否讓 ChatResponse.stopped 未停止時省略鍵（FastAPI 回應亦然）。

只用本機 TestClient 與合成值；記錄倉外行為，不是驗收。
用法：cd services/gateway && uv run python ../../probes/streaming_stopped_field_probe.py
"""

import importlib.metadata as m
from typing import Literal
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
print("[探針] 版本:", {k: m.version(k) for k in ("pydantic", "fastapi")})
class R(BaseModel):
    answer: str | None
    thinking: str | None = None
    stopped: Literal[True] | None = Field(default=None, exclude_if=lambda v: v is None)
print("[探針] model_dump 未停止:", R(answer=None).model_dump())
print("[探針] model_dump_json 已停止:", R(answer="", stopped=True).model_dump_json())
app = FastAPI()
@app.get("/a", response_model=R)
def a(): return R(answer=None)
@app.get("/b", response_model=R)
def b(): return R(answer="x", stopped=True)
c = TestClient(app)
print("[探針] FastAPI 回應 未停止:", c.get("/a").json(), "已停止:", c.get("/b").json())
print("[探針] 讀回舊資料（無鍵）:", R.model_validate({"answer": "x"}).stopped)
