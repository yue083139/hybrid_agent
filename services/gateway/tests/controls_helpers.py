"""測試用固定控制快照；產品程式一律經 lifespan 載入的 ProviderControls。"""

from hybrid_gateway.provider_controls import FACTORY


class FixedControls:
    def __init__(self, snapshot=FACTORY):
        self.state = snapshot

    def snapshot(self):
        return self.state

    def load(self, folder):
        """固定快照不讀檔；需要驗真實載入的測試請用 ProviderControls。"""


ALLOW = FixedControls()
