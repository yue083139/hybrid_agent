"""history-data-controls 提案期探針：現有刪除與儲存行為實錄。

第一段只用測試用 MemoryBackend 與合成資料，實錄 ConversationStore 的刪除與租約競態；
第二段在新建、無網路、tmpfs 的具名探針容器（產品同一 Redis 映像）實錄
DEL 後 AOF 是否仍含舊密文、BGREWRITEAOF 後是否消失。不碰產品資料、金鑰或 volume。
輸出只含固定狀態字與計數，不含訊息內容。
"""

import asyncio
import base64
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(ROOT / "services/gateway/src"),
    str(ROOT / "services/gateway/tests"),
]

from history_helpers import MemoryBackend
from hybrid_gateway.conversation_models import (
    ContextUsage,
    ConversationChat,
)
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.models import ChatResponse, Target

REDIS_IMAGE = (
    "redis@sha256:858f009f9709ce576febc734aa78b8f6d624b82571f9ddb6bda4377c833b3499"
)
LABEL = "hybrid_agent.probe=history-data-controls"
KEY = base64.urlsafe_b64encode(b"\0" * 32)
TARGET = Target(provider="ollama", model="probe")
results = {}


def record(name, value):
    results[name] = value
    print(f"{name}: {value}")


async def code_of(awaitable):
    try:
        await awaitable
        return "OK"
    except HistoryError as error:
        return error.code


def chat(revision):
    return ConversationChat(
        request_id=str(uuid.uuid4()),
        expected_revision=revision,
        message="合成訊息",
        target=TARGET,
    )


def answer():
    return ChatResponse(
        level="SAFE",
        categories=[],
        spans=[],
        reason_code="CLEAN",
        route="LOCAL",
        answer="合成回答",
        requested_provider="ollama",
        sources=[],
    )


async def store_part():
    clock = [1000.0]
    backend = MemoryBackend()
    store = ConversationStore(backend, KEY, clock=lambda: clock[0])

    # 1. 刪除須帶 revision；舊 revision 被拒。
    c = await store.create(TARGET)
    record("delete_stale_revision", await code_of(store.delete(c.id, c.revision + 1)))
    record("delete_current_revision", await code_of(store.delete(c.id, c.revision)))
    record("read_after_delete", await code_of(store.get(c.id)))
    record("keys_after_delete", len(await backend.keys()))

    # 2. reserved（尚未 started）期間刪除：不檢查 reservation，直接刪成功。
    c = await store.create(TARGET)
    work = await store.reserve(c.id, chat(c.revision))
    busy = (await store.load(c.id))[0].conversation
    record("delete_while_reserved", await code_of(store.delete(c.id, busy.revision)))
    record("start_after_delete", await code_of(store.start(c.id, work.token)))

    # 3. started 期間刪除：同樣成功；之後 complete／renew 以固定錯誤失敗，不復活。
    c = await store.create(TARGET)
    work = await store.reserve(c.id, chat(c.revision))
    await store.start(c.id, work.token)
    busy = (await store.load(c.id))[0].conversation
    record("delete_while_started", await code_of(store.delete(c.id, busy.revision)))
    record("renew_after_delete", await code_of(store.renew(c.id, work.token)))
    usage = ContextUsage(included_turns=0, omitted_turns=0, input_characters=1)
    record(
        "complete_after_delete",
        await code_of(store.complete(c.id, work.token, answer(), usage)),
    )
    record("keys_after_complete", len(await backend.keys()))

    # 4. 逐筆刪除 N 筆需 N 次讀＋N 次 CAS 寫；中途失敗留下半刪狀態。
    ids = [(await store.create(TARGET)).id for _ in range(5)]
    backend.writes = 0
    backend.fail_at = 3
    outcome = []
    for cid in ids:
        c = await store.get(cid)
        outcome.append(await code_of(store.delete(cid, c.revision)))
    backend.fail_at = None
    record("sequential_delete_outcomes", ",".join(outcome))
    record("keys_after_partial_delete_all", len(await backend.keys()))

    # 5. 時間欄位：updated_at 為 UTC，可作保留期限判準；created_at 不隨改名更新。
    c = await store.create(TARGET)
    clock[0] += 86400 * 40
    c2 = await store.update(c.id, c.revision, title="改名")
    record("updated_at_moves_on_rename", c2.updated_at > c.updated_at)
    record("created_at_stable_on_rename", c2.created_at == c.created_at)

    # 6. 保存欄位：使用者原文與還原後回答以原樣存入密文（不另存遮罩版）。
    c = await store.create(TARGET)
    work = await store.reserve(c.id, chat(c.revision))
    await store.start(c.id, work.token)
    await store.complete(c.id, work.token, answer(), usage)
    turn = (await store.get(c.id)).turns[0]
    record("stored_turn_fields", ",".join(sorted(type(turn).model_fields)))
    record("stored_message_is_raw", turn.message == "合成訊息")
    record("stored_answer_is_restored", turn.result.answer == "合成回答")

    # 7. 提案輪架構 M3：reserved 而租約逾期者，get() 不修復，永遠保持 pending。
    c = await store.create(TARGET)
    await store.reserve(c.id, chat(c.revision))
    clock[0] += 3600
    stale = await store.get(c.id)
    record("reserved_expired_still_pending", stale.pending_request_id is not None)


def echo_part():
    # 提案輪紅隊 B1 重現：還原用全域對照表，存檔只存當則 spans，後輪回答會吐出前輪原文。
    from hybrid_gateway.conversation_context import project, serialize
    from hybrid_gateway.models import Span
    from hybrid_gateway.rules import restore

    secret = "A" + "1" * 9
    rows = [
        ("user", "我的身分證 " + secret),
        ("assistant", "收到"),
        ("user", "剛剛那個號碼再念一次"),
    ]
    original, bounds = serialize(rows)
    row_spans = [[Span(start=6, end=16, type="TW_NATIONAL_ID")], [], []]
    merged, _, mapping = project(rows, original, bounds, row_spans, [])
    answer = restore("您的號碼是 〔遮罩_1〕", mapping)
    record("echo_current_turn_spans", len(row_spans[-1]))
    record("echo_context_level", "SENSITIVE" if merged else "SAFE")
    record("echo_restored_answer_contains_prior_secret", secret in answer)


def aggregate_part():
    # 提案 v0.2 紅隊回驗：整體判定範圍投影到當則訊息後出境遮罩，但不存檔；當則 spans 為空。
    from hybrid_gateway.conversation_context import project, serialize
    from hybrid_gateway.models import Span

    word = "藍" + "鯨"
    rows = [("user", "專案代號 " + word + " 下週上線")]
    original, bounds = serialize(rows)
    start = original.index(word)
    merged, masked, _ = project(
        rows,
        original,
        bounds,
        [[]],
        [Span(start=start, end=start + 2, type="USER_MASK")],
    )
    record("aggregate_current_turn_spans", 0)
    record("aggregate_context_level", "SENSITIVE" if merged else "SAFE")
    record("aggregate_sent_text_masked", word not in masked)
    record("aggregate_stored_message_still_raw", word in rows[-1][1])


def docker(*args, check=True):
    result = subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    if check and result.returncode:
        raise RuntimeError("DOCKER_PROBE_FAILED")
    return result.stdout.strip()


def aof_contains(name, marker):
    out = docker(
        "exec", name, "sh", "-c", f"grep -rl {marker} /data/appendonlydir || true"
    )
    return len([line for line in out.splitlines() if line])


def rewrites(name):
    info = docker("exec", name, "redis-cli", "INFO", "persistence")
    for line in info.splitlines():
        if line.startswith("aof_rewrites:"):
            return int(line.split(":", 1)[1])
    return None


def redis_part():
    name = "hybrid-hdc-probe-" + uuid.uuid4().hex[:12]
    docker(
        "run",
        "-d",
        "--name",
        name,
        "--label",
        LABEL,
        "--network",
        "none",
        "--tmpfs",
        "/data:rw,size=8m",
        REDIS_IMAGE,
        "redis-server",
        "--appendonly",
        "yes",
        "--appendfsync",
        "always",
        "--maxmemory",
        "256mb",
        "--maxmemory-policy",
        "noeviction",
        "--aof-load-truncated",
        "no",
        "--save",
        "",
    )
    try:
        for _ in range(50):
            if docker("exec", name, "redis-cli", "PING", check=False) == "PONG":
                break
            time.sleep(0.1)
        record(
            "redis_version",
            docker("exec", name, "redis-cli", "INFO", "server")
            .split("redis_version:")[1]
            .split()[0],
        )
        cfg = docker(
            "exec", name, "redis-cli", "--raw", "CONFIG", "GET", "auto-aof-rewrite-*"
        ).splitlines()
        record("auto_aof_rewrite", dict(sorted(zip(cfg[::2], cfg[1::2], strict=False))))
        marker = "PROBECIPHER" + uuid.uuid4().hex
        docker(
            "exec", name, "redis-cli", "SET", "history:v1:conversation:probe", marker
        )
        record("aof_files_with_marker_after_set", aof_contains(name, marker))
        docker("exec", name, "redis-cli", "DEL", "history:v1:conversation:probe")
        record("aof_files_with_marker_after_del", aof_contains(name, marker))
        before = rewrites(name)
        record("aof_rewrites_field_present", before is not None)
        docker("exec", name, "redis-cli", "BGREWRITEAOF")
        for _ in range(50):
            info = docker("exec", name, "redis-cli", "INFO", "persistence")
            if (
                "aof_rewrite_in_progress:0" in info
                and "aof_rewrite_scheduled:0" in info
            ):
                break
            time.sleep(0.1)
        time.sleep(0.5)
        record("aof_files_with_marker_after_rewrite", aof_contains(name, marker))
        record(
            "aof_last_bgrewrite_status",
            info.split("aof_last_bgrewrite_status:")[1].split()[0],
        )
        # 重寫計數須在刪除之後增加，才能證明重寫涵蓋該次刪除。
        record("aof_rewrites_increased_after_del", rewrites(name) > before)
        # WAITAOF 在 BGREWRITEAOF 之後仍可確認耐久。
        record(
            "waitaof_after_rewrite",
            docker("exec", name, "redis-cli", "WAITAOF", "1", "0", "2000").split(),
        )
    finally:
        labels = json.loads(
            docker("inspect", name, "--format", "{{json .Config.Labels}}")
        )
        if labels.get("hybrid_agent.probe") == "history-data-controls":
            docker("rm", "-f", name)


if __name__ == "__main__":
    asyncio.run(store_part())
    echo_part()
    aggregate_part()
    redis_part()
    print("PROBE_DONE")
