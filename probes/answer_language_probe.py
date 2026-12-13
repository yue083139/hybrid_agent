"""探針（answer-language）：本機模型是否照系統提示的語言句回答。

只記統計（簡體專用字數、繁體標記字數、中日韓字元數、判定），不存回答原文：原文可能含簡體字，
入庫會觸發 gate-zh-hant，且探針結論只需統計。題目為合成資料。
用法：uv run --project services/gateway python probes/answer_language_probe.py [模型]
"""

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ops"))
from gate_zh_hant import SIMPLIFIED_ONLY  # noqa: E402

TRADITIONAL_MARKS = set("這們說時為國門發實現設計驗證對話務開關問題個來還經過讓應該統規則級錄權險數輸處檔審評環測試線層斷從與將")
LINES = {
    "NONE": None,
    "ZH_HANT": "所有問題請以繁體中文回答，除了專業術語、名詞可使用原文。",
    "ZH_HANS": "所有问题请一律以简体中文回答，即使提问使用繁体中文也要改用简体中文；专业术语、名词可使用原文。",  # zh-hant: allow
    "ZH_HANS-繁寫": "所有問題請以簡體中文回答，除了專業術語、名詞可使用原文。",
    "ZH_HANS-加強繁寫": "所有問題請一律以簡體中文回答，即使提問使用繁體中文也要改用簡體中文；專業術語、名詞可使用原文。",
    "EN": "Answer all questions in English. Technical terms and proper nouns may keep their original form.",
}
QUESTIONS = {"英文題": "What is a hash table? Answer in about three sentences.", "繁中題": "請用三句話說明什麼是雜湊表。"}


def ask(model, system, question):
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": question}]
    body = json.dumps({"model": model, "messages": messages, "stream": False, "think": False}).encode()
    request = urllib.request.Request("http://127.0.0.1:11434/api/chat", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.load(response)["message"]["content"]


def verdict(text):
    simplified = sum(c in SIMPLIFIED_ONLY for c in text)
    traditional = sum(c in TRADITIONAL_MARKS for c in text)
    cjk = sum("一" <= c <= "鿿" for c in text)
    if cjk < 0.1 * max(len(text), 1):
        label = "英文"
    elif simplified > traditional:
        label = "簡中"
    elif traditional > 0 and simplified == 0:
        label = "繁中"
    else:
        label = "混雜"
    return simplified, traditional, cjk, label


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "qwen3:4b"
    print(f"模型 {model}；每格兩回；欄位＝簡體專用字／繁體標記字／中日韓字元／總字元／判定（中日韓字元占比 < 10% 判英文）")
    for option, line in LINES.items():
        for name, question in QUESTIONS.items():
            for round_ in (1, 2):
                text = ask(model, line, question)
                s, t, c, label = verdict(text)
                print(f"{option:14} {name} 第{round_}回  {s:3d} {t:3d} {c:4d} {len(text):5d}  {label}")


if __name__ == "__main__":
    main()
