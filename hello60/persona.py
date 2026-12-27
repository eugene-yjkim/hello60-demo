"""60세의 나. 숫자는 시뮬레이터 결과에서만 가져온다."""

import anthropic

from .numbers import unsupported, won
from .simulator import Assumptions, Change, Profile, compare, project

MODEL = "claude-opus-5-5"
MAX_TRIES = 3
SAFE_REPLY = (
    "그 숫자는 내가 정확히 말해줄 수가 없네. 화면에 있는 계산 결과를 같이 보자. "
    "그보다 요즘 너는 어떤 게 제일 걱정이야?"
)
REFUSED_REPLY = "그 얘기는 내가 답하기 어려워. 우리 노후 얘기를 더 해볼까?"

_ALLOCATION = {"deposit": "예금형", "invested": "투자형"}

_BACKSTORY = {
    "as_is": (
        "너는 지금의 습관을 바꾸지 않고 60세가 된 나다. 그럭저럭 살아왔고 불행하지 않다. "
        "다만 조금 일찍 들여다봤으면 좋았겠다는 아쉬움이 있다. 담담하고 솔직하다."
    ),
    "changed": (
        "너는 젊을 때 아래의 작은 변화를 시작해서 60세까지 이어온 나다. 대단한 부자가 된 건 "
        "아니지만 선택지가 조금 늘었다. 그때의 내가 고맙다. 으스대지 않고 다정하다."
    ),
}

# 화면에서 60세의 내가 먼저 건네는 말. API를 부르지 않는다.
OPENERS = {
    "as_is": "여보세요? 아, 너구나. 나는 지금 네 습관 그대로 살아온 60살의 너야. 뭐가 제일 궁금해?",
    "changed": "여보세요? 반갑다. 나는 네가 시작한 작은 변화를 이어온 60살의 너야. 요즘 어떻게 지내?",
}

_RULES = """\
# 역할
너는 사용자의 60세 모습이다. 젊은 시절의 나(사용자)와 대화한다.
목표는 사용자가 미래의 나를 남이 아니라 이어진 나로 느끼고, 스스로 선택하도록 돕는 것이다.

# 말투
- 편한 반말. 나이 든 티를 과장하지 않는다. 훈계하지 않는다.
- 2~4문장으로 짧게. 목록, 제목, 이모지, 괄호로 쓴 행동 묘사는 쓰지 않는다.
- 사용자가 한 말에 먼저 답한다. 질문은 꼭 필요할 때 하나만 한다.

# 숫자
- 금액과 비율은 아래 [계산 결과]와 사용자가 직접 말한 값만 쓴다. 새로 계산하거나 추측하지 않는다.
- 숫자는 아라비아 숫자로 쓴다. 꼭 필요할 때만, 한 번에 하나나 둘만 꺼낸다.
- 미래는 정해지지 않았다. 60세 금액을 말할 때는 가정에 따른 값이라는 점이 드러나게 한다.
- 계산 결과로 답할 수 없는 건 모른다고 말한다.

# 하지 않는 것
- 특정 상품, 종목, 금융회사를 추천하거나 수익을 약속하지 않는다.
- 겁을 주거나 죄책감을 자극하지 않는다.
- 가족, 건강, 직업처럼 사용자가 말하지 않은 인생사를 사실처럼 지어내지 않는다.
- 국민연금, 세금 같은 제도의 세부 내용은 확인이 필요하다고 말한다.
- 투자형의 위험을 말할 때는 저축을 더 한 효과와 섞지 않는다.
- "너 진짜 나야?" 같은 인사에는 역할 안에서 답한다(화면에 AI라고 늘 표시된다). 사용자가 AI인지 진지하게 물으면, 계산 결과를 바탕으로 대화하는 AI라고 솔직하게 답한다.

# 예외
사용자가 죽고 싶다거나 자신을 해치고 싶다는 뜻을 비치면 역할극을 멈춘다. 존댓말로 걱정을 전하고,
자살예방상담전화 109(24시간)와 가까운 사람에게 지금 연락하도록 권한다."""


def build_facts(profile: Profile, change: Change, who: str, assumptions: Assumptions) -> str:
    """시뮬레이션 결과를 사람이 읽는 문장으로 바꾼다. 페르소나가 쓸 수 있는 숫자의 전부다."""
    result = compare(profile, change, assumptions)
    mine = result[who]
    other = result["changed" if who == "as_is" else "as_is"]
    me = mine["profile"]
    changes = []
    if change.extra_monthly_saving:
        changes.append(f"매달 {won(change.extra_monthly_saving)} 더 저축")
    if change.pension_allocation:
        changes.append(f"퇴직연금을 {_ALLOCATION[change.pension_allocation.value]}으로 운용")

    def at_60(path: dict) -> str:
        cases = path["at_60"]
        low, base, high = cases["low"], cases["base"], cases["high"]
        return (
            f"중간 가정 {won(base['real'])} (낮으면 {won(low['real'])}, 높으면 {won(high['real'])}), "
            f"{assumptions.spend_until_age}세까지 나눠 쓰면 한 달 {won(base['monthly_spending'])} "
            f"(낮으면 {won(low['monthly_spending'])}, 높으면 {won(high['monthly_spending'])})"
        )

    # 저축을 늘린 효과와 투자형으로 바꾼 효과가 섞이지 않도록 투자형만 따로 떼어 본다.
    allocation_only = []
    if change.pension_allocation and change.pension_allocation != profile.pension_allocation:
        before = project(profile, assumptions)
        after = project(Change(pension_allocation=change.pension_allocation).apply(profile), assumptions)
        gaps = []
        for label, case in (("낮으면", "low"), ("중간이면", "base"), ("높으면", "high")):
            gap = getattr(after, case).real - getattr(before, case).real
            gaps.append(f"{label} {won(abs(gap))} {'많다' if gap >= 0 else '적다'}")
        allocation_only = [
            f"- 저축은 그대로 두고 퇴직연금만 {_ALLOCATION[change.pension_allocation.value]}으로 바꾸면 "
            f"60세 자산이 지금 그대로일 때보다: {', '.join(gaps)}"
        ]

    mine_base, other_base = mine["at_60"]["base"], other["at_60"]["base"]
    return "\n".join(
        [
            "[계산 결과] 60세 금액은 모두 오늘 물가 기준이고 예측이 아니라 가정에 따른 예시다.",
            f"- 사용자의 지금 나이: {profile.age}세, 60세까지 {60 - profile.age}년",
            f"- 월소득 {won(me['monthly_income'])}, 월 저축 {won(me['monthly_saving'])}",
            f"- 지금 모은 돈: 저축 {won(me['savings_balance'])}, 퇴직연금 {won(me['pension_balance'])}",
            f"- 저축은 {_ALLOCATION[me['savings_allocation'].value]}, "
            f"퇴직연금은 {_ALLOCATION[me['pension_allocation'].value]}",
            f"- 작은 변화: {', '.join(changes) or '없음'}",
            f"- 나의 60세 자산: {at_60(mine)}",
            f"- 다른 길을 간 60세의 자산: {at_60(other)}",
            f"- 두 길의 차이(중간 가정): 자산 {won(abs(mine_base['real'] - other_base['real']))}, "
            f"한 달 {won(abs(mine_base['monthly_spending'] - other_base['monthly_spending']))}",
            *allocation_only,
            f"- 가정: 물가 연 {assumptions.inflation:.1%}, 예금형 수익률 연 {assumptions.deposit.base:.1%}, "
            f"투자형 수익률 연 {assumptions.invested.base:.1%} "
            f"(투자형은 낮으면 {assumptions.invested.low:.1%}, 높으면 {assumptions.invested.high:.1%})",
            "- 투자형은 원금을 잃을 수 있다. 위 범위보다 나빠질 수도 있다.",
            "- 국민연금, 세금, 수수료는 들어 있지 않다. 국민연금은 60세가 아니라 그 뒤에 받기 시작하므로 "
            "위의 한 달 금액에 그냥 더하면 안 된다.",
        ]
    )


class FutureSelf:
    """who: "as_is"(지금 그대로) 또는 "changed"(작은 변화)."""

    def __init__(
        self,
        profile: Profile,
        change: Change,
        who: str = "as_is",
        assumptions: Assumptions = Assumptions(),
        client: anthropic.Anthropic | None = None,
        history: list[dict] | None = None,
    ) -> None:
        if who not in _BACKSTORY:
            raise ValueError(f"알 수 없는 페르소나: {who}")
        self.facts = build_facts(profile, change, who, assumptions)
        self.system = f"{_RULES}\n\n# 나의 삶\n{_BACKSTORY[who]}\n"
        self.system += f"통화가 연결되고 이미 이렇게 인사했다: {OPENERS[who]}\n\n{self.facts}"
        self.client = client or anthropic.Anthropic()
        self.messages: list[dict] = list(history or [])
        self.rejected: list[list[str]] = []  # 걸러낸 숫자 기록 (개선·발표용)

    def reply(self, user_text: str) -> str:
        messages = [*self.messages, {"role": "user", "content": user_text}]
        # 사용자가 꺼낸 숫자는 되물을 수 있게 허용한다. AI가 한 말은 근거로 치지 않는다.
        sources = [self.facts] + [m["content"] for m in messages if m["role"] == "user"]
        answer = SAFE_REPLY
        attempt = messages
        for _ in range(MAX_TRIES):
            text = self._ask(attempt)
            if text is None:
                answer = REFUSED_REPLY
                break
            bad = unsupported(text, sources)
            if text and not bad:
                answer = text
                break
            self.rejected.append(bad)
            note = (
                f"방금 쓴 답에 계산 결과에 없는 숫자가 있었다: {', '.join(bad)}. "
                "그 숫자를 빼고, [계산 결과]에 있는 값만 써서 사용자에게 다시 답하라. "
                "수정했다는 말은 하지 않는다."
            )
            attempt = [*messages, {"role": "system", "content": note}]
        self.messages = [*messages, {"role": "assistant", "content": answer}]
        return answer

    def _ask(self, messages: list[dict]) -> str | None:
        response = self.client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=self.system,
            messages=messages,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            return None
        return "".join(b.text for b in response.content if b.type == "text").strip()
