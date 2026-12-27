"""60세 시점의 자산을 계산한다. LLM을 쓰지 않으며 같은 입력이면 늘 같은 결과가 나온다.

금액 단위는 원, 비율은 연 기준 소수(0.02 = 2%)다.
"""

from dataclasses import asdict, dataclass, replace
from enum import Enum

TARGET_AGE = 60


class Allocation(str, Enum):
    DEPOSIT = "deposit"  # 예금형
    INVESTED = "invested"  # 투자형


@dataclass(frozen=True)
class ReturnRange:
    low: float
    base: float
    high: float


@dataclass(frozen=True)
class Assumptions:
    """설명용 예시 값. 예측이 아니다."""

    inflation: float = 0.02
    wage_growth: float = 0.02
    deposit: ReturnRange = ReturnRange(0.015, 0.025, 0.035)
    invested: ReturnRange = ReturnRange(0.01, 0.05, 0.08)
    spend_until_age: int = 90

    def __post_init__(self) -> None:
        rates = (
            self.inflation,
            self.wage_growth,
            *asdict(self.deposit).values(),
            *asdict(self.invested).values(),
        )
        if any(rate <= -1 for rate in rates):
            raise ValueError("비율은 -100%보다 커야 합니다")
        if self.spend_until_age <= TARGET_AGE:
            raise ValueError(f"생활비를 쓰는 나이는 {TARGET_AGE}세보다 많아야 합니다")


@dataclass(frozen=True)
class Profile:
    age: int
    monthly_income: int
    monthly_saving: int
    savings_balance: int = 0
    pension_balance: int = 0
    savings_allocation: Allocation = Allocation.DEPOSIT
    pension_allocation: Allocation = Allocation.DEPOSIT

    def __post_init__(self) -> None:
        if not 19 <= self.age < TARGET_AGE:
            raise ValueError(f"나이는 19세 이상 {TARGET_AGE}세 미만이어야 합니다")
        amounts = (
            self.monthly_income,
            self.monthly_saving,
            self.savings_balance,
            self.pension_balance,
        )
        if any(amount < 0 for amount in amounts):
            raise ValueError("금액은 0 이상이어야 합니다")
        if self.monthly_saving > self.monthly_income:
            raise ValueError("월 저축액이 월소득보다 많습니다")


@dataclass(frozen=True)
class Change:
    """60세 B가 실천한 작은 변화."""

    extra_monthly_saving: int = 0
    pension_allocation: Allocation | None = None

    def apply(self, profile: Profile) -> Profile:
        return replace(
            profile,
            monthly_saving=profile.monthly_saving + self.extra_monthly_saving,
            pension_allocation=self.pension_allocation or profile.pension_allocation,
        )


@dataclass(frozen=True)
class Outcome:
    nominal: int  # 60세 시점의 금액
    real: int  # 오늘 물가로 바꾼 금액
    contributed: int  # 지금 잔액 + 앞으로 넣은 돈 (명목)
    monthly_spending: int  # spend_until_age까지 나눠 쓸 때 한 달 금액 (오늘 물가)


@dataclass(frozen=True)
class Projection:
    low: Outcome
    base: Outcome
    high: Outcome


def monthly_rate(annual: float) -> float:
    return (1 + annual) ** (1 / 12) - 1


def _level_payment(balance: float, rate: float, months: int) -> float:
    if abs(rate) < 1e-12:
        return balance / months
    return balance * rate / (1 - (1 + rate) ** -months)


def _outcome(profile: Profile, assumptions: Assumptions, case: str) -> Outcome:
    def annual_return(allocation: Allocation) -> float:
        return getattr(getattr(assumptions, allocation.value), case)

    savings_rate = monthly_rate(annual_return(profile.savings_allocation))
    pension_rate = monthly_rate(annual_return(profile.pension_allocation))
    savings = float(profile.savings_balance)
    pension = float(profile.pension_balance)
    contributed = savings + pension
    years = TARGET_AGE - profile.age

    for year in range(years):
        # DC형: 해마다 한 달치 월급을 열두 달로 나눠 넣는다.
        pension_payment = (
            profile.monthly_income * (1 + assumptions.wage_growth) ** year / 12
        )
        for _ in range(12):
            savings = savings * (1 + savings_rate) + profile.monthly_saving
            pension = pension * (1 + pension_rate) + pension_payment
            contributed += profile.monthly_saving + pension_payment

    nominal = savings + pension
    real = nominal / (1 + assumptions.inflation) ** years

    # 60세 이후에는 두 경로 모두 예금형으로 굴리며 나눠 쓴다고 본다.
    real_annual = (1 + getattr(assumptions.deposit, case)) / (
        1 + assumptions.inflation
    ) - 1
    months = (assumptions.spend_until_age - TARGET_AGE) * 12
    spending = _level_payment(real, monthly_rate(real_annual), months)

    return Outcome(round(nominal), round(real), round(contributed), round(spending))


def project(profile: Profile, assumptions: Assumptions = Assumptions()) -> Projection:
    return Projection(
        *(_outcome(profile, assumptions, case) for case in ("low", "base", "high"))
    )


def compare(
    profile: Profile, change: Change, assumptions: Assumptions = Assumptions()
) -> dict:
    """페르소나에게 넘길 결과. 대화 속 숫자는 여기 있는 값만 쓴다."""
    changed = change.apply(profile)
    return {
        "assumptions": asdict(assumptions),
        "as_is": {
            "profile": asdict(profile),
            "at_60": asdict(project(profile, assumptions)),
        },
        "changed": {
            "profile": asdict(changed),
            "at_60": asdict(project(changed, assumptions)),
        },
    }


def _demo() -> None:
    profile = Profile(
        age=28, monthly_income=3_000_000, monthly_saving=500_000,
        savings_balance=10_000_000, pension_balance=3_000_000,
    )
    change = Change(
        extra_monthly_saving=100_000, pension_allocation=Allocation.INVESTED
    )
    result = compare(profile, change)
    print("28세, 월급 300만 원, 월 저축 50만 원 (가정에 따른 예시, 오늘 물가)")
    for key, label in (("as_is", "지금 그대로"), ("changed", "월 10만 원 더 + 퇴직연금 투자형")):
        at_60 = result[key]["at_60"]
        print(f"\n{label}")
        for case, name in (("low", "낮게"), ("base", "중간"), ("high", "높게")):
            row = at_60[case]
            print(
                f"  {name}: 60세 자산 {row['real'] / 1e8:.2f}억 원, "
                f"90세까지 월 {row['monthly_spending'] / 1e4:,.0f}만 원"
            )


if __name__ == "__main__":
    _demo()
