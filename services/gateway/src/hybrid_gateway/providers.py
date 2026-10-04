"""真雲端轉接器由 provider-adapters 提供；目前不發出網路請求。"""


async def call_provider(provider: str, model: str, message: str, api_key) -> str:
    raise RuntimeError("供應商轉接器尚未實作")
