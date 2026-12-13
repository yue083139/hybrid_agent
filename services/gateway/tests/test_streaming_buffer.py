"""streaming-replies design D3：釋出緩衝的性質測試（切段窮舉＋固定種子隨機）。

金鑰與片段皆為合成值；本檔不連任何外部服務。
"""

import itertools
import random
import re

import pytest
from hybrid_gateway.streaming import ReleaseBuffer, StreamFailure

from hybrid_gateway.rules import restore

SECRET = "sk-" + "0" * 17 + "a0a0"  # 自我重疊的合成金鑰，前綴與本體共用字元
MAPPING = {"〔遮罩_1〕": "A123456789", "〔遮罩_12〕": "合成甲", "〔遮罩_2〕": "0912000000"}
PLACEHOLDER = re.compile(r"〔遮罩_[0-9]+〕")

TEXTS = [
    "你好〔遮罩_1〕。",
    "〔遮罩_12〕與〔遮罩_1〕與〔遮罩_2〕",
    "前綴〔遮罩_9〕不在對照表〔遮",
    "孤立〔遮後接別字〔遮罩_x〕〔〔遮罩_2〕",
    "金鑰前幾碼 sk-000 不同的尾巴",
    "結尾是金鑰開頭 sk-0000",
    "無占位符的一般回答，含換行\n第二行",
    "",
]
LEAKY = [
    "回答中出現金鑰 " + SECRET + " 之後",
    SECRET,
    "s" + "k-" + "0" * 17 + "a0" + "a0a0",  # 重疊位置含完整金鑰
]


def splits(text, pieces):
    for cuts in itertools.combinations(range(1, len(text)), pieces - 1):
        bounds = (0, *cuts, len(text))
        yield [text[a:b] for a, b in itertools.pairwise(bounds)]


def all_splits(text):
    yield [text]
    for pieces in (2, 3):
        if len(text) >= pieces:
            yield from splits(text, pieces)
    rng = random.Random(20261213)
    for _ in range(500):
        if len(text) < 2:
            break
        cuts = sorted(rng.sample(range(1, len(text)), rng.randint(1, min(8, len(text) - 1))))
        bounds = (0, *cuts, len(text))
        yield [text[a:b] for a, b in itertools.pairwise(bounds)]


def run(chunks, secret=SECRET, full=None):
    buffer = ReleaseBuffer(MAPPING, secret)
    sent, raw_cuts, consumed = [], [], 0
    for chunk in chunks:
        sent.append(buffer.feed(chunk))
        consumed += len(chunk)
        raw_cuts.append(consumed - buffer.pending_length)
        assert secret is None or secret not in "".join(sent)
    sent.append(buffer.finish("".join(chunks) if full is None else full))
    return sent, raw_cuts


@pytest.mark.parametrize("text", TEXTS)
def test_release_buffer_properties(text):
    expected = restore(text, MAPPING)
    spans = [m.span() for m in PLACEHOLDER.finditer(text) if m.group() in MAPPING]
    for chunks in all_splits(text):
        sent, raw_cuts = run(chunks)
        # ② 無論切點，逐段還原的串接等於整段一次還原
        assert "".join(sent) == expected, chunks
        # ③ 每次釋出後的原文切點不落在對照表內占位符的內部
        for cut in raw_cuts:
            assert not any(start < cut < end for start, end in spans), (chunks, cut)


@pytest.mark.parametrize("text", LEAKY)
def test_release_buffer_never_emits_full_secret(text):
    for chunks in all_splits(text):
        buffer = ReleaseBuffer(MAPPING, SECRET)
        sent = []
        with pytest.raises(StreamFailure) as failure:
            for chunk in chunks:
                sent.append(buffer.feed(chunk))
            buffer.finish(text)
        # ④ 全文含金鑰時結局必為失敗，且失敗前已送串接不含金鑰（① 亦由此覆蓋）
        assert failure.value.code == "PROVIDER_ERROR"
        assert SECRET not in "".join(sent), chunks


def test_stream_consistency_mismatch_is_error():
    buffer = ReleaseBuffer(MAPPING, SECRET)
    buffer.feed("逐段收到的")
    with pytest.raises(StreamFailure) as failure:
        buffer.finish("完成物件不同的全文")
    assert failure.value.code == "PROVIDER_ERROR"


def test_released_text_excludes_pending():
    """停止時保存的只有已釋出部分；扣住的金鑰前綴與未閉合占位符不得進入保存值（design D6）。"""
    buffer = ReleaseBuffer(MAPPING, SECRET)
    shown = buffer.feed("已顯示〔遮罩_1〕的部分 sk-00")
    assert shown == buffer.released_text == "已顯示A123456789的部分 "
    held = ReleaseBuffer(MAPPING, SECRET)
    shown = held.feed("前文〔遮") + held.feed("罩_2")
    assert shown == held.released_text == "前文"


def test_local_buffer_has_no_secret():
    buffer = ReleaseBuffer({"〔遮罩_3〕": "指示片段"}, None)
    assert buffer.feed("本地〔遮罩_") + buffer.feed("3〕回答 sk-0") == "本地指示片段回答 sk-0"
    assert buffer.finish("本地〔遮罩_3〕回答 sk-0") == ""
