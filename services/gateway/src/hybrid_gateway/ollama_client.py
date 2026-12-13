"""本地 Ollama：不追蹤轉址、不採環境代理，不將回應或例外寫入日誌。"""

import asyncio
import json
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA, build_request, parse_output
from hybrid_gateway.models import clip_thinking

# 分類與偵測的上下文；截斷線與 risk.CHUNK 的最壞編碼上界都由它推導（device-fit-classifier D1）。
CLASSIFIER_NUM_CTX = 8192
TRUNCATION_LINE = CLASSIFIER_NUM_CTX - 1024
# 長輸入的本機回答才用；短的沿用分類上下文以免同一模型重載（D3）。
LOCAL_LONG_NUM_CTX = 16384
LOCAL_SHORT_LIMIT = 3000
# 閒置卸載；重新載入失敗走既有 CLASSIFIER_UNAVAILABLE（D2）。
KEEP_ALIVE = "10m"
OVERFLOW_NOTICE = "（本機回答超過上下文長度，後段可能偏離原題；請縮短問題後重試）"


@dataclass(frozen=True)
class LocalAnswer:
    text: str
    thinking: str | None


class LocalStreamError(Exception):
    """本地串流回答失敗（含缺 done 行）；不帶上游內容。"""


class ModelFailure(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class OllamaClient:
    def __init__(self, base_url: str, model: str, transport=None):
        url = urlsplit(base_url)
        if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"} or url.username:
            raise ValueError("Ollama 位址必須為本機 HTTP 服務")
        self.model = model
        self.client = httpx.AsyncClient(
            base_url=base_url, timeout=30, trust_env=False, follow_redirects=False, transport=transport
        )
        self.ready = False

    async def structured(self, messages, schema):
        data = await self._call(
            {
                "model": self.model,
                "messages": messages,
                "format": schema,
                "stream": False,
                "think": False,
                "keep_alive": KEEP_ALIVE,
                "options": {"temperature": 0, "num_ctx": CLASSIFIER_NUM_CTX},
            }
        )
        count = data.get("prompt_eval_count")
        if type(count) is not int or count < 0:
            raise ModelFailure("CLASSIFIER_INVALID_OUTPUT")
        if count >= TRUNCATION_LINE:
            raise ModelFailure("CLASSIFIER_TRUNCATED")
        return data["message"]["content"]

    async def _preflight(self, model_id):
        # 迴環端點仍可能代理雲端；每次送內容前重新確認服務與模型。
        status = await self.client.get("/api/status")
        status.raise_for_status()
        configuration = status.json()
        if (
            not isinstance(configuration, dict)
            or not isinstance(configuration.get("cloud"), dict)
            or configuration["cloud"].get("disabled") is not True
        ):
            raise ModelFailure("CLASSIFIER_UNAVAILABLE")
        metadata = await self.client.post("/api/show", json={"model": model_id})
        metadata.raise_for_status()
        model = metadata.json()
        if (
            not isinstance(model, dict)
            or model.get("remote_host")
            or model.get("remote_model")
            or not isinstance(model.get("details"), dict)
            or model["details"].get("format") != "gguf"
            or not isinstance(model.get("model_info"), dict)
            or not model["model_info"]
        ):
            raise ModelFailure("CLASSIFIER_UNAVAILABLE")

    async def _call(self, payload, *, read_timeout=30):
        try:
            await self._preflight(payload["model"])
            response = await self.client.post(
                "/api/chat",
                json=payload,
                timeout=httpx.Timeout(read_timeout, connect=30, write=30, pool=30),
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or data.get("done") is not True:
                raise ModelFailure("CLASSIFIER_INVALID_OUTPUT")
            if not isinstance(data.get("message"), dict) or not isinstance(
                data["message"].get("content"), str
            ):
                raise ModelFailure("CLASSIFIER_INVALID_OUTPUT")
            return data
        except ModelFailure:
            raise
        except (ValueError, TypeError, RecursionError):
            raise ModelFailure("CLASSIFIER_INVALID_OUTPUT") from None
        except Exception:
            raise ModelFailure("CLASSIFIER_UNAVAILABLE") from None

    async def warmup(self):
        try:
            request = build_request("你好")
            async with asyncio.timeout(30):
                result = await self.structured(request.messages, OUTPUT_SCHEMA)
            self.ready = parse_output(result) is not None
        except Exception:
            self.ready = False

    async def answer(self, message: str, model: str | None = None, system: str | None = None) -> LocalAnswer:
        # 不帶 think：think:false 時思考型模型仍推理並混入正文；think:true 對不支援思考的模型回 400。
        # 不設 num_predict（負責人 2026-12-09 裁）；溢出只能事後以計數推斷，Ollama 不給原生訊號。
        size = len(system or "") + len(message)
        num_ctx = CLASSIFIER_NUM_CTX if size <= LOCAL_SHORT_LIMIT else LOCAL_LONG_NUM_CTX
        data = await self._call(
            {
                "model": model or self.model,
                "messages": ([{"role": "system", "content": system}] if system is not None else [])
                + [{"role": "user", "content": message}],
                "stream": False,
                "keep_alive": KEEP_ALIVE,
                "options": {"num_ctx": num_ctx},
            },
            read_timeout=None,
        )
        reply = data["message"]
        text = reply["content"]
        prompt, generated = data.get("prompt_eval_count"), data.get("eval_count")
        if type(prompt) is int and type(generated) is int and prompt + generated >= num_ctx:
            text = text + "\n\n" + OVERFLOW_NOTICE
        return LocalAnswer(text=text, thinking=clip_thinking(reply.get("thinking")))

    async def answer_stream(
        self, message: str, model: str | None = None, system: str | None = None, *, on_text
    ) -> LocalAnswer:
        """同 answer，但 stream:true 逐行交 on_text。

        溢出提示當最後一段交出，維持串接不變量（streaming-replies D4）。
        """
        size = len(system or "") + len(message)
        num_ctx = CLASSIFIER_NUM_CTX if size <= LOCAL_SHORT_LIMIT else LOCAL_LONG_NUM_CTX
        payload = {
            "model": model or self.model,
            "messages": ([{"role": "system", "content": system}] if system is not None else [])
            + [{"role": "user", "content": message}],
            "stream": True,
            "keep_alive": KEEP_ALIVE,
            "options": {"num_ctx": num_ctx},
        }
        try:
            await self._preflight(payload["model"])
            texts, thoughts, final = [], [], None
            # 讀取不設逾時：思考型模型可能長時間不出正文（同 answer 的 read_timeout=None）。
            async with self.client.stream(
                "POST", "/api/chat", json=payload, timeout=httpx.Timeout(None, connect=30, write=30, pool=30)
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    reply = data.get("message") if isinstance(data, dict) else None
                    if not isinstance(reply, dict) or not isinstance(reply.get("content"), str):
                        raise ValueError()
                    if isinstance(reply.get("thinking"), str):
                        thoughts.append(reply["thinking"])
                    if reply["content"]:
                        texts.append(reply["content"])
                        await on_text(reply["content"])
                    if data.get("done") is True:
                        final = data
                        break
            if final is None:
                raise ValueError()
        except asyncio.CancelledError:
            raise
        except Exception:
            raise LocalStreamError() from None
        text = "".join(texts)
        prompt, generated = final.get("prompt_eval_count"), final.get("eval_count")
        if type(prompt) is int and type(generated) is int and prompt + generated >= num_ctx:
            notice = "\n\n" + OVERFLOW_NOTICE
            await on_text(notice)
            text += notice
        return LocalAnswer(text=text, thinking=clip_thinking("".join(thoughts) or None))
