"""名單比對的位置回推：以「基字＋後隨組合字元」為單位正規化並剝除格式字元；只用合成字串。"""

import json
import sys
import unicodedata


def ignorable(char):
    code = ord(char)
    return unicodedata.category(char) == "Cf" or 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF


def clusters(text):
    start = 0
    for position in range(1, len(text) + 1):
        if position == len(text) or not (unicodedata.combining(text[position]) or ignorable(text[position])):
            yield start, position
            start = position


def fold(text):
    out, index = [], []
    for start, end in clusters(text):
        piece = "".join(c for c in text[start:end] if not ignorable(c))
        piece = unicodedata.normalize("NFKC", piece).casefold()
        out.append(piece)
        index.extend([(start, end)] * len(piece))
    return "".join(out), index


def whole(text):
    stripped = "".join(c for c in text if not ignorable(c))
    return unicodedata.normalize("NFKC", stripped).casefold()


def find(text, needle):
    folded, index = fold(text)
    target = whole(needle)
    hits, start = [], folded.find(target)
    while start != -1 and target:
        hits.append([index[start][0], index[start + len(target) - 1][1]])
        start = folded.find(target, start + len(target))
    return hits, whole(text).count(target)


cases = {
    "全形英數": ("專案代號ＰＲＯＪ－Ａ與proj-a", "PROJ-A"),
    "大小寫": ("Project Falcon 與 project falcon", "PROJECT FALCON"),
    "ß 展開": ("Straße", "strasse"),
    "合字 ﬁ": ("ﬁnance 部門", "finance"),
    "預組與分解並存": ("café 與 café", "café"),
    "只有分解": ("請看 café 菜單", "café"),
    "零寬空白切開": ("鳳​凰計畫", "鳳凰計畫"),
    "軟連字號切開": ("Fal­con", "falcon"),
    "異體字選擇符": ("鳳︀凰計畫", "鳳凰計畫"),
    "中文不變": ("合約代號甲乙丙", "甲乙丙"),
}
report = {}
for name, (text, needle) in cases.items():
    hits, whole_count = find(text, needle)
    report[name] = {
        "hits": hits,
        "slices": [text[a:b] for a, b in hits],
        "whole_count": whole_count,
        "fallback": whole_count != len(hits),
    }
json.dump(report, sys.stdout, ensure_ascii=False, indent=1)
