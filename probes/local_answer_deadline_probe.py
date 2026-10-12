"""無讀取期限與移除總期限的合成依賴探針。"""
import asyncio

import httpx

print(httpx.Timeout(None, connect=30, write=30, pool=30).as_dict())


async def probe():
    async with asyncio.timeout(0.001) as deadline:
        deadline.reschedule(None)
        await asyncio.sleep(0.01)
        print("reschedule(None):", deadline.when(), "expired:", deadline.expired())


asyncio.run(probe())
