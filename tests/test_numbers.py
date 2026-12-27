import pytest

from hello60.numbers import find_money, unsupported, won


@pytest.mark.parametrize(
    "amount, text",
    [
        (273_456_789, "2억 7,300만 원"),
        (820_000, "82만 원"),
        (200_000_000, "2억 원"),
        (99_999_999, "1억 원"),
        (0, "0만 원"),
    ],
)
def test_won(amount, text):
    assert won(amount) == text


@pytest.mark.parametrize(
    "text, amount",
    [
        ("2억 7,300만 원", 273_000_000),
        ("2억 7천만 원", 270_000_000),
        ("2억 7천", 270_000_000),
        ("2.7억", 270_000_000),
        ("5천만 원", 50_000_000),
        ("82만 원", 820_000),
        ("3,000,000원", 3_000_000),
    ],
)
def test_find_money(text, amount):
    assert [value for _, value in find_money(text)] == [pytest.approx(amount)]


def test_ages_and_years_are_not_money():
    assert find_money("28세인 네가 32년 뒤 60세가 되면") == []


def test_supported_numbers_pass_with_rounding():
    sources = ["자산 2억 7,300만 원, 한 달 82만 원, 물가 연 2.0%"]
    assert unsupported("약 2억 7천만 원, 한 달 80만 원쯤, 물가는 2%", sources) == []


def test_made_up_numbers_are_caught():
    sources = ["자산 2억 7,300만 원, 물가 연 2.0%"]
    assert unsupported("5억 원은 있어야 해. 7%는 벌어.", sources) == ["5억", "7%"]
