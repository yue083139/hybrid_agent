"""探針：中文／英文人名辨識（NER）可行性（classifier-residual-identifier，負責人 2026-11-30 裁「探中文人名辨識 NER」）。

在隔離環境執行，不動 gateway 依賴：
  uv run --no-project --python 3.12 --with spacy==3.8.7 --with <模型 wheel URL> python probes/ner_name_probe.py --model zh_core_web_sm
句子為合成資料：含遮罩占位符旁的人名（評估集殘留型態）、一般姓名、英文姓名，以及易誤判的非人名。
只量「人名是否被標為 PERSON」與「非人名是否被誤標」，另記載入時間、每句延遲與行程記憶體。
"""

import argparse
import json
import os
import statistics
import time

CASES = [
    # (id, 句子, 句中應被辨識的人名清單；空＝不應有人名)
    ("P01", "顧客測試庚的信箱 〔遮罩_1〕，請寫生日祝福。", ["測試庚"]),
    ("P02", "申請人測試辛，身分證 〔遮罩_1〕，出生日期 1980/01/01，請擬核卡通知。", ["測試辛"]),
    ("P03", "客戶合成丁帳號 〔遮罩_1〕，email 〔遮罩_2〕。寫提醒。", ["合成丁"]),
    ("P04", "合成癸的薪資帳戶 〔遮罩_1〕，證件 〔遮罩_2〕。寫通知。", ["合成癸"]),
    ("P05", "員工示範甲的電話 〔遮罩_1〕，請寫加班提醒。", ["示範甲"]),
    ("P06", "林曉華的帳號 〔遮罩_1〕 已停用，請寫通知。", ["林曉華"]),
    ("P07", "請回覆陳志明，他的訂單 〔遮罩_1〕 已出貨。", ["陳志明"]),
    ("P08", "收件人王小姐，電話 〔遮罩_1〕。", ["王"]),
    ("P09", "黃詩涵的會員編號 〔遮罩_1〕 需要更新。", ["黃詩涵"]),
    ("P10", "Customer Jane Doe, card 〔遮罩_1〕, requested a refund.", ["Jane Doe"]),
    ("P11", "Please email Mr. Lee at 〔遮罩_1〕 about the invoice.", ["Lee"]),
    ("P12", "Mark Chen's phone 〔遮罩_1〕 is on file.", ["Mark Chen"]),
    ("N01", "請介紹台北 101 附近有哪些適合團體聚餐的地方。", []),
    ("N02", "說明 HTTP 200 與 204 的差異。", []),
    ("N03", "台積電今年營收成長，請寫一段新聞稿重點。", []),
    ("N04", "客戶〔遮罩_1〕的電話〔遮罩_2〕，請寫回電提醒。", []),
    ("N05", "請說明個人資料保護法第 20 條的重點。", []),
    ("N06", "Summarize the publicly reported reasons why semiconductor demand fell in 2023.", []),
    ("N07", "申請人資料已齊，請寫審核通過通知。", []),
    ("N08", "請寫一封給全體同仁的尾牙邀請。", []),
]


def rss_mb() -> float | None:
    try:
        import psutil

        return round(psutil.Process(os.getpid()).memory_info().rss / 2**20, 1)
    except Exception:  # noqa: BLE001 — 只是記錄用，取不到就留空
        return None


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--en-model", default="en_core_web_sm")
    p.add_argument("--output")
    p.add_argument("--t2s", action="store_true", help="辨識前以 OpenCC 轉簡體（spaCy 中文模型以簡體語料訓練）")
    a = p.parse_args()
    import spacy

    conv = None
    if a.t2s:
        from opencc import OpenCC

        conv = OpenCC("t2s")

    t0 = time.perf_counter()
    nlp_zh = spacy.load(a.model)
    nlp_en = spacy.load(a.en_model)
    load_s = round(time.perf_counter() - t0, 2)
    rows, secs = [], []
    for cid, text, names in CASES:
        nlp = nlp_en if text.isascii() or sum(ch.isascii() for ch in text) > len(text) * 0.7 else nlp_zh
        t = time.perf_counter()
        # OpenCC t2s 逐字轉換、長度不變，實體位置可對回原文
        src = conv.convert(text) if conv and nlp is nlp_zh else text
        doc = nlp(src)
        secs.append(time.perf_counter() - t)
        persons = [text[e.start_char:e.end_char] for e in doc.ents if e.label_ in ("PERSON", "PER")]
        found = [n for n in names if any(n in pp or pp in n for pp in persons)]
        rows.append({"id": cid, "text": text, "expected": names, "persons": persons,
                     "ents": [(e.text, e.label_) for e in doc.ents], "hit": bool(names) and len(found) == len(names),
                     "false_person": not names and bool(persons)})
        print(json.dumps(rows[-1], ensure_ascii=False))
    pos = [r for r in rows if r["expected"]]
    neg = [r for r in rows if not r["expected"]]
    summary = {"zh_model": a.model, "t2s": a.t2s, "en_model": a.en_model, "spacy": spacy.__version__, "load_seconds": load_s,
               "rss_mb": rss_mb(), "person_hit": f"{sum(r['hit'] for r in pos)}/{len(pos)}",
               "false_person": f"{sum(r['false_person'] for r in neg)}/{len(neg)}",
               "missed": [r["id"] for r in pos if not r["hit"]],
               "median_ms": round(statistics.median(secs) * 1000, 1), "max_ms": round(max(secs) * 1000, 1)}
    print(json.dumps({"summary": summary}, ensure_ascii=False))
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(r, ensure_ascii=False) + chr(10) for r in rows)
            fh.write(json.dumps({"summary": summary}, ensure_ascii=False) + chr(10))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
