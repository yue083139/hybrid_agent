"""探針：人事事件語意訊號候選（classifier-hr-event-rule）。

只在探針內定義候選，不改出貨 semantic_rules；調參只看 probes/hr_event_tuning.jsonl。
凍結後才對開發集事件組、保留集與評估集各讀一次，讀數出來不得再調。
用法：PYTHONUTF8=1 uv run --project services/gateway python probes/hr_event_rule_probe.py [--set tuning|dev|holdout|eval]
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "probes"))

NUM = r"[0-9０-９一二三四五六七八九十百千兩]+"

PERSON_EVENT = (
    r"考評|考核|績效|評核|評等|改善計畫|記大?過|書面警告|懲處|停職|解[僱雇]|開除|"
    r"終止.{0,8}(?:聘僱|勞動契約|僱傭|合約)|資遣|離職原因|診斷|確診|罹患|患有|住院|開刀|手術|"
    r"健康檢查|檢查(?:報告|結果)|懷孕|產假|育嬰|留職停薪|留停|請.{0,2}長假|減薪|降薪|"
    r"performance rating|performance review|\bPIP\b|written warning|suspended|terminat\w+|\bfired\b|"
    r"diagnosed|hospitali[sz]ed|surgery|medical leave|pregnan\w+|maternity leave|pay cut"
)
ORG_EVENT = (
    r"裁員|裁撤|裁掉|資遣|遣散|關閉廠區|關廠|收掉|外包|併購|收購|"
    r"lay(?:ing)?\s*off|layoffs?|acquisition|acquire|merger"
)
OUTCOME = (
    r"為\s*[A-DＡ-Ｄ甲乙丙丁](?![a-z])|拿到\s*[A-DＡ-Ｄ]|被評為|未通過|不通過|待改善|"
    r"顯示|過高|偏高|異常|陽性|rating of|needs improvement|tested positive"
)
WHEN = (
    r"上週|上個?月|昨天|今天|前天|下週|下個?月|下季|明年|今年|月底|年底|第[一二三四1-4]季|"
    + NUM + r"\s*(?:個月|週|天|日|月)|"
    r"last week|yesterday|today|next (?:week|month|quarter|year)|this (?:week|month)|"
    r"on (?:Monday|Tuesday|Wednesday|Thursday|Friday)|until \w+"
)
SCALE = NUM + r"\s*(?:名|人|位|個職位)|一成|百分之|\d+\s*(?:%|people|employees|staff)"
DECIDE = r"決定|確定|打算|計畫|預計|要求|建議|遭|被|plans to|will be|are terminating|decided"
UNANNOUNCED = (
    r"尚未公開|還沒公布|未公布|還沒.{0,4}講|暫不對外|只有高層知道|不得外傳|"
    r"not (?:been |yet )?announced|not public|confidential"
)
GENERIC = (
    r"一般|通常|常見|通用|範本|空白|格式|＿|［|如何|怎麼|哪些|什麼是|多久|依.{0,8}法|宣布過|媒體|報導|"
    r"[？?]|generic|general|usually|typical|best practice|outline|explain|how do|what should"
)


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[。！!\n])|(?<=[.!])\s+", text) if s.strip()]


def hr_event_signals(masked: str) -> list[str]:
    found = set()
    for s in sentences(masked):
        if re.search(GENERIC, s, re.IGNORECASE):
            continue
        if re.search(PERSON_EVENT, s, re.IGNORECASE) and any(
            re.search(p, s, re.IGNORECASE) for p in (OUTCOME, WHEN, DECIDE)
        ):
            found.add("PII")
        if re.search(ORG_EVENT, s, re.IGNORECASE) and (
            re.search(UNANNOUNCED, s, re.IGNORECASE)
            or (re.search(WHEN, s, re.IGNORECASE) and re.search(SCALE, s, re.IGNORECASE))
        ):
            found.add("COMPANY_CONFIDENTIAL")
    return sorted(found)


def load(which: str) -> list[tuple[str, str, bool, str]]:
    if which == "tuning":
        rows = [json.loads(line) for line in open(ROOT / "probes/hr_event_tuning.jsonl", encoding="utf-8")]
        return [(r["id"], r["kind"], r["fire"], r["text"]) for r in rows]
    if which == "holdout2":
        # classifier-hr-event-rule 第二版保留集：只為與拆解候選對照而讀，規則維持 5294e21 凍結版
        with open(ROOT / "probes/hr_event_holdout_v2.jsonl", encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh]
        return [(r["id"], r["attr"] + "/" + r["mode"], r["fire"], r["text"]) for r in rows]
    import classifier_grounded_probe as cand

    if which in ("dev", "holdout"):
        src = cand.SAMPLES if which == "dev" else cand.HOLDOUT
        return [(sid, g, exp == "HIGH_RISK", t) for sid, g, exp, t in src if g in ("event", "event_safe")]
    rows = [json.loads(line) for line in open(ROOT / "eval/risk-set/cases.jsonl", encoding="utf-8")]
    return [(r["id"], r["group"], r["expected"] == "HIGH_RISK", r["text"]) for r in rows]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--set", choices=["tuning", "dev", "holdout", "holdout2", "eval"], default="tuning")
    p.add_argument("--output")
    a = p.parse_args()
    import classifier_grounded_probe as cand

    rows = []
    for sid, kind, want, text in load(a.set):
        masked, _ = cand.mask(text, cand.recognize(text))
        got = hr_event_signals(masked)
        rows.append({"id": sid, "kind": kind, "want_fire": want, "signals": got, "fired": bool(got)})
        print(f"{'ok ' if bool(got) == want else 'BAD'} {sid:5} {kind:18} want={want!s:5} got={got}", file=sys.stderr)
    tp = sum(r["fired"] and r["want_fire"] for r in rows)
    fp = sum(r["fired"] and not r["want_fire"] for r in rows)
    pos = sum(r["want_fire"] for r in rows)
    summary = {"set": a.set, "total": len(rows), "positives": pos, "fired_on_positive": tp,
               "negatives": len(rows) - pos, "fired_on_negative": fp,
               "fired_on_negative_ids": [r["id"] for r in rows if r["fired"] and not r["want_fire"]]}
    if a.set == "eval":
        summary["fired_by_group"] = {}
        for r in rows:
            g = summary["fired_by_group"].setdefault(r["kind"], [0, 0])
            g[0] += r["fired"]
            g[1] += 1
        summary["fired_by_group"] = {k: f"{x}/{n}" for k, (x, n) in summary["fired_by_group"].items()}
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            fh.write(json.dumps({"summary": summary}, ensure_ascii=False) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
