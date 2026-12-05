"""逐碼位 NFKC＋casefold 比對的位置回推是否可靠；只用合成字串。"""

import json
import sys
import unicodedata


def fold(text):
    out, index = [], []
    for position, char in enumerate(text):
        piece = unicodedata.normalize("NFKC", char).casefold()
        out.append(piece)
        index.extend([position] * len(piece))
    return "".join(out), index


def find(text, needle):
    folded, index = fold(text)
    target, _ = fold(needle)
    hits, start = [], folded.find(target)
    while start != -1 and target:
        hits.append([index[start], index[start + len(target) - 1] + 1])
        start = folded.find(target, start + 1)
    return hits


cases = {
    "全形英數": ("專案代號ＰＲＯＪ－Ａ與proj-a", "PROJ-A"),
    "大小寫": ("Project Falcon 與 project falcon", "PROJECT FALCON"),
    "ß 展開": ("Straße", "strasse"),
    "合字 ﬁ": ("ﬁnance 部門", "finance"),
    "組合附加符號": ("café 與 café", "café"),
    "中文不變": ("合約代號甲乙丙", "甲乙丙"),
}
report = {}
for name, (text, needle) in cases.items():
    hits = find(text, needle)
    report[name] = {
        "hits": hits,
        "slices": [text[a:b] for a, b in hits],
        "whole_nfkc_equal": unicodedata.normalize("NFKC", text).casefold() == fold(text)[0],
    }
json.dump(report, sys.stdout, ensure_ascii=False, indent=1)
