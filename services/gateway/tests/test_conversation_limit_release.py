"""保存完成結果撞會話容量上限時，該輪須立即收尾，不得懸到租約到期。"""

import test_conversation_api
from test_conversation_api import chat_body, create

from hybrid_gateway import egress
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.providers import ProviderAnswer

setup = test_conversation_api.setup
HUGE = "合" * (1024 * 1024)  # UTF-8 3 MiB，超過每會話 2 MiB 上限


def test_complete_over_limit_releases_turn_immediately(setup, monkeypatch):
    make, _, calls = setup
    answers = iter([HUGE, "合成短回答"])

    async def provider(*args, **kwargs):
        calls.append(args[2])
        return ProviderAnswer(text=next(answers), sources=[])

    monkeypatch.setattr(egress, "call_provider", provider)
    with make() as client:
        row = create(client)
        path = "/v1/conversations/" + row["id"]
        first = chat_body(row["revision"])
        response = client.post(path + "/chat", json=first)
        assert response.status_code == 429 and response.json() == {"code": "HISTORY_LIMIT"}

        state = client.get(path).json()
        assert state["pending_request_id"] is None
        turn = state["turns"][-1]
        assert turn["request_id"] == first["request_id"]
        assert (turn["status"], turn["error_code"], turn["result"]) == ("failed", "HISTORY_LIMIT", None)

        again = client.post(path + "/chat", json=first)
        assert again.status_code == 429 and again.json() == {"code": "HISTORY_LIMIT"}
        assert len(calls) == 1

        follow = client.post(path + "/chat", json=chat_body(state["revision"]))
        assert follow.status_code == 200 and follow.json()["turn"]["status"] == "completed"
        assert len(calls) == 2


def test_release_write_failure_keeps_original_limit_error(setup, monkeypatch):
    make, _, calls = setup

    async def provider(*args, **kwargs):
        calls.append(args[2])
        return ProviderAnswer(text=HUGE, sources=[])

    async def broken_fail(self, cid, token, code):
        raise HistoryError("HISTORY_UNAVAILABLE")

    monkeypatch.setattr(egress, "call_provider", provider)
    monkeypatch.setattr(ConversationStore, "fail", broken_fail)
    with make() as client:
        row = create(client)
        response = client.post("/v1/conversations/" + row["id"] + "/chat", json=chat_body(row["revision"]))
        assert response.status_code == 429 and response.json() == {"code": "HISTORY_LIMIT"}
