from types import SimpleNamespace

import pytest

from hello60.persona import MAX_TRIES, REFUSED_REPLY, SAFE_REPLY, FutureSelf
from hello60.simulator import Allocation, Change, Profile

PROFILE = Profile(28, 3_000_000, 500_000, 10_000_000, 3_000_000)
CHANGE = Change(100_000, Allocation.INVESTED)


class FakeClient:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.beta = SimpleNamespace(messages=self)

    def create(self, **request):
        self.requests.append(request)
        text = self.replies.pop(0)
        if text is None:
            return SimpleNamespace(stop_reason="refusal", content=[])
        return SimpleNamespace(
            stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)]
        )


def future_self(*replies, who="as_is"):
    client = FakeClient(*replies)
    return FutureSelf(PROFILE, CHANGE, who, client=client), client


def test_facts_come_from_the_simulator():
    me, _ = future_self()
    assert "나의 60세 자산: 중간 가정 2억 7,300만 원" in me.facts
    assert "다른 길을 간 60세의 자산: 중간 가정 3억 6,200만 원" in me.facts


def test_two_personas_swap_mine_and_other():
    me, _ = future_self(who="changed")
    assert "나의 60세 자산: 중간 가정 3억 6,200만 원" in me.facts
    assert "월 저축 60만 원" in me.facts


def test_investment_effect_is_separated_from_extra_saving():
    me, _ = future_self(who="changed")
    line = next(l for l in me.facts.splitlines() if "퇴직연금만 투자형" in l)
    assert "낮으면" in line and "적다" in line.split(",")[0]


def test_good_reply_is_kept_in_history():
    me, client = future_self("2억 7,300만 원쯤 돼.", "응.")
    assert me.reply("얼마 모았어?") == "2억 7,300만 원쯤 돼."
    me.reply("그래?")
    assert [m["role"] for m in client.requests[1]["messages"]] == [
        "user", "assistant", "user",
    ]


def test_made_up_number_is_rewritten_and_never_shown():
    me, client = future_self("10억 원 있어.", "잘 지내고 있어.")
    assert me.reply("얼마 모았어?") == "잘 지내고 있어."
    assert me.rejected == [["10억"]]
    assert client.requests[1]["messages"][-1]["role"] == "system"
    assert "10억" not in str(me.messages)


def test_gives_safe_reply_when_rewrites_keep_failing():
    me, _ = future_self(*["10억 원 있어."] * MAX_TRIES)
    assert me.reply("얼마 모았어?") == SAFE_REPLY


def test_numbers_the_user_said_are_allowed():
    me, _ = future_self("5억 원이 목표구나.")
    assert me.reply("난 5억 원 모으고 싶어") == "5억 원이 목표구나."


def test_refusal_gets_a_plain_reply():
    me, _ = future_self(None)
    assert me.reply("...") == REFUSED_REPLY


def test_unknown_persona():
    with pytest.raises(ValueError):
        future_self(who="rich")
