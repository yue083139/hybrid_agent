"""本地 Ollama：不追蹤轉址、不採環境代理，不將回應或例外寫入日誌。"""

import asyncio
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA, build_request, parse_output
from hybrid_gateway.models import clip_thinking


@dataclass(frozen=True)
class LocalAnswer:
    text: str
    thinking: str | None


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
                "keep_alive": -1,
                "options": {"temperature": 0, "num_ctx": 16384},
            }
        )
        count = data.get("prompt_eval_count")
        if type(count) is not int or count < 0:
            raise ModelFailure("CLASSIFIER_INVALID_OUTPUT")
        if count >= 16384 - 1024:
            raise ModelFailure("CLASSIFIER_TRUNCATED")
        return data["message"]["content"]

    async def _call(self, payload, *, read_timeout=30):
        try:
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
            metadata = await self.client.post("/api/show", json={"model": payload["model"]})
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
        data = await self._call(
            {
                "model": model or self.model,
                "messages": ([{"role": "system", "content": system}] if system is not None else [])
                + [{"role": "user", "content": message}],
                "stream": False,
                "keep_alive": -1,
                "options": {"num_ctx": 16384},
            },
            read_timeout=None,
        )
        message = data["message"]
        return LocalAnswer(text=message["content"], thinking=clip_thinking(message.get("thinking")))
