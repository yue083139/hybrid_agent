"""匯出全部會話（history-data-controls D7–D9）。

遮罩版只用已存欄位、不重新判定：
- 助手回答與思考一律不輸出——還原用的是跨上下文的全域對照表，已存欄位無法證明回答不含前輪原文。
- 使用者訊息只輸出 route=CLOUD 且非覆寫的已完成輪次——整體判定的遮罩範圍不存檔，
  CLOUD_MASKED 輪的訊息可能含已存欄位涵蓋不到的原文。
- 輸出的訊息再以全會話 spans／highlights／marks／revised_marks 的原文子字串聯集替換（跨輪回聲）。
本模組不得匯入任何出境、推論或金鑰庫程式（架構測試守）。
"""

import re
from datetime import datetime

FORMAT = "hybrid_agent.history-export"
DEFAULT_TITLE = re.compile(r"^新對話 [0-9]+$")
HIDDEN_TITLE = "〔已略標題〕"


def ranges(turn):
    found = []
    if turn.result is not None:
        found += [(s.start, s.end, s.type) for s in turn.result.spans]
        found += [(h.start, h.end, "標示") for h in turn.result.highlights]
    found += [(m.start, m.end, "標示") for m in turn.marks]
    # revised_marks 欄位目前在基線內，但 override-three-choices 契約第 9 項仍待負責人批准；
    # 以 getattr 讀取，負責人不批而 revert 該欄位時本函式仍正確（缺席或 null 只取其餘三者）。
    found += [(m.start, m.end, "標示") for m in (getattr(turn, "revised_marks", None) or [])]
    return found


def sensitive_texts(conversation):
    """回傳 {原文子字串: 類型}；任一範圍不合法回 None，呼叫端整個會話一律不輸出訊息。"""
    texts = {}
    for turn in conversation.turns:
        for start, end, kind in ranges(turn):
            if not 0 <= start < end <= len(turn.message):
                return None
            text = turn.message[start:end]
            if text.strip():
                texts.setdefault(text, kind)
    return texts


def mask(message, texts):
    # 長字串先換，避免短字串先切斷較長片段。
    for text in sorted(texts, key=len, reverse=True):
        message = message.replace(text, f"〔遮罩:{texts[text]}〕")
    return message


def exportable(turn):
    r = turn.result
    return (
        turn.status == "completed"
        and r is not None
        and r.route == "CLOUD"
        and r.level != "HIGH_RISK"
        and r.reason_code != "USER_OVERRIDE"
    )


def masked_conversation(c):
    texts = sensitive_texts(c)
    turns = []
    for turn in c.turns:
        r = turn.result
        show = texts is not None and exportable(turn)
        turns.append(
            {
                "request_id": turn.request_id,
                "created_at": turn.created_at.isoformat(),
                "status": turn.status,
                "level": r.level if r else None,
                "route": r.route if r else None,
                "reason_code": r.reason_code if r else None,
                "categories": list(r.categories) if r else [],
                "withheld": not show,
                "message": mask(turn.message, texts) if show else None,
            }
        )
    return {
        "id": c.id,
        "title": c.title if DEFAULT_TITLE.fullmatch(c.title) else HIDDEN_TITLE,
        "target": c.target.model_dump(mode="json"),
        "created_at": c.created_at.isoformat(),
        "updated_at": c.updated_at.isoformat(),
        "turns": turns,
    }


def build_export(conversations, mode, now: datetime):
    if mode == "original":
        rows = [c.model_dump(mode="json") for c in conversations]
    else:
        rows = [masked_conversation(c) for c in conversations]
    return {
        "format": FORMAT,
        "version": 1,
        "mode": mode,
        "exported_at": now.isoformat(),
        "conversations": rows,
    }


def filename(mode, now: datetime):
    return f"hybrid-agent-history-{now.strftime('%Y%m%d')}-{mode}.json"
