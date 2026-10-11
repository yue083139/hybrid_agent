"""本機 Redis 的合成快照 CAS 真棧，不讀寫產品會話。"""
from uuid import uuid4

import redis

from hybrid_gateway.history_redis import CAS

r = redis.Redis(host="127.0.0.1", port=16379, socket_timeout=3, single_connection_client=True)
prefix = "probe:conversation-number:" + str(uuid4()) + ":"
script = CAS.replace("history:v1:conversation:", prefix)
first, new, extra = [prefix + name for name in ("first", "new", "extra")]


def create(snapshot):
    keys = [new, *snapshot]
    return r.eval(script, len(keys), *keys, "create", b"", b"synthetic-new", "snapshot", *snapshot.values())


try:
    assert create({}) == 1
    assert r.execute_command("WAITAOF", 1, 0, 2000) == [1, 0]
    r.delete(new)
    print("empty snapshot + WAITAOF: PASS")
    r.set(first, b"synthetic-old")
    snapshot = {first: b"synthetic-old"}
    r.set(first, b"synthetic-renamed")
    assert create(snapshot) == 0 and r.get(new) is None
    print("renamed ciphertext rejected: PASS")
    r.delete(first)
    assert create(snapshot) == 0 and r.get(new) is None
    print("deleted snapshot rejected: PASS")
    r.set(first, b"synthetic-old")
    r.set(extra, b"synthetic-concurrent")
    assert create(snapshot) == 0 and r.get(new) is None
    print("concurrent insertion rejected: PASS")
    r.delete(extra)
    assert create(snapshot) == 1
    assert r.execute_command("WAITAOF", 1, 0, 2000) == [1, 0]
    print("current snapshot + WAITAOF: PASS")
finally:
    r.delete(first, new, extra)
    r.close()
