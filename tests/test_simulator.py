import json

import pytest

from hello60.simulator import (
    Allocation,
    Assumptions,
    Change,
    Profile,
    ReturnRange,
    compare,
    project,
)


def flat(rate=0.0, **kwargs):
    same = ReturnRange(rate, rate, rate)
    values = dict(inflation=0.0, wage_growth=0.0, deposit=same, invested=same)
    return Assumptions(**(values | kwargs))


def test_zero_return_is_just_the_money_put_in():
    # 1년: 저축 12 x 10만 + 퇴직연금 한 달치 120만 + 기존 100만 = 340만
    profile = Profile(59, 1_200_000, 100_000, savings_balance=1_000_000)
    base = project(profile, flat()).base
    assert base.nominal == base.real == base.contributed == 3_400_000
    assert base.monthly_spending == round(3_400_000 / 360)


def test_balance_compounds_annually():
    # 100만 원을 10%로 2년: 100만 x 1.1 x 1.1 = 121만
    profile = Profile(58, 0, 0, savings_balance=1_000_000)
    assert project(profile, flat(0.10)).base.nominal == 1_210_000


def test_monthly_contributions_match_annuity_formula():
    # 월말 납입 연금의 종가: C x ((1+r)^n - 1) / r
    profile = Profile(50, 1_000_000, 100_000)
    rate = 1.05 ** (1 / 12) - 1
    factor = ((1 + rate) ** 120 - 1) / rate
    expected = (100_000 + 1_000_000 / 12) * factor
    assert project(profile, flat(0.05)).base.nominal == pytest.approx(expected, abs=1)


def test_inflation_reduces_real_value():
    # 물가 10%로 2년: 121만 / 1.21 = 100만
    profile = Profile(58, 0, 0, savings_balance=1_210_000)
    base = project(profile, flat(inflation=0.10)).base
    assert base.nominal == 1_210_000
    assert base.real == 1_000_000


def test_wage_growth_raises_only_pension_contributions():
    # 첫해 120만, 둘째 해 132만
    profile = Profile(58, 1_200_000, 0)
    assert project(profile, flat(wage_growth=0.10)).base.nominal == 2_520_000


def test_spending_uses_up_the_balance_exactly():
    profile = Profile(59, 0, 0, savings_balance=100_000_000)
    base = project(profile, flat(0.03)).base
    rate = 1.03 ** (1 / 12) - 1
    balance = base.real
    for _ in range(360):
        balance = balance * (1 + rate) - base.monthly_spending
    assert balance == pytest.approx(0, abs=1_000)


def test_invested_has_a_wider_range_and_can_do_worse():
    deposit = Profile(28, 3_000_000, 0)
    invested = Change(pension_allocation=Allocation.INVESTED).apply(deposit)
    d, i = project(deposit), project(invested)
    assert i.low.nominal < d.low.nominal
    assert i.high.nominal > d.high.nominal


def test_extra_saving_helps_in_every_case():
    result = compare(Profile(28, 3_000_000, 500_000), Change(100_000))
    for case in ("low", "base", "high"):
        before = result["as_is"]["at_60"][case]["real"]
        assert result["changed"]["at_60"][case]["real"] > before


def test_result_can_be_sent_as_json():
    change = Change(pension_allocation=Allocation.INVESTED)
    data = json.loads(json.dumps(compare(Profile(28, 3_000_000, 500_000), change)))
    assert data["changed"]["profile"]["pension_allocation"] == "invested"


@pytest.mark.parametrize(
    "args", [(18, 1, 0), (60, 1, 0), (30, -1, 0), (30, 100, 101)]
)
def test_rejects_impossible_profiles(args):
    with pytest.raises(ValueError):
        Profile(*args)


def test_rejects_change_that_exceeds_income():
    with pytest.raises(ValueError):
        Change(extra_monthly_saving=600_000).apply(Profile(30, 1_000_000, 500_000))
