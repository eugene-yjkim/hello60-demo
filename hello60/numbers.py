"""금액을 한국어로 쓰고, 대화에 근거 없는 금액·비율이 섞였는지 찾는다."""

import re

_NUM = r"\d[\d,]*(?:\.\d+)?"
# 예: 2억 7,300만 원 / 2.7억 / 5천만 원 / 82만 원 / 3,000,000원
_MONEY = re.compile(
    rf"(?:(?P<eok>{_NUM})\s*억(?:\s*(?P<eok_man>{_NUM})\s*(?P<eok_unit>천만|백만|만|천))?"
    rf"|(?P<man>{_NUM})\s*(?P<unit>천만|백만|만)"
    rf"|(?P<won>{_NUM})(?=\s*원))"
)
_PERCENT = re.compile(rf"({_NUM})\s*(?:%|퍼센트|프로(?!그))")
_UNITS = {"천만": 10_000_000, "백만": 1_000_000, "만": 10_000, "천": 10_000_000}


def _value(text: str) -> float:
    return float(text.replace(",", ""))


def won(amount: float) -> str:
    """1억 이상은 100만 원, 그 아래는 1만 원 단위로 반올림한다."""
    step = 1_000_000 if abs(amount) >= 100_000_000 else 10_000
    man = round(amount / step) * step // 10_000
    eok, rest = divmod(man, 10_000)
    parts = [f"{eok:,}억"] if eok else []
    if rest or not eok:
        parts.append(f"{rest:,}만")
    return " ".join(parts) + " 원"


def find_money(text: str) -> list[tuple[str, float]]:
    found = []
    for match in _MONEY.finditer(text):
        if match["eok"]:
            amount = _value(match["eok"]) * 100_000_000
            if match["eok_man"]:
                amount += _value(match["eok_man"]) * _UNITS[match["eok_unit"]]
        elif match["man"]:
            amount = _value(match["man"]) * _UNITS[match["unit"]]
        else:
            amount = _value(match["won"])
        found.append((match[0].strip(), amount))
    return found


def find_percents(text: str) -> list[tuple[str, float]]:
    return [(m[0].strip(), _value(m[1])) for m in _PERCENT.finditer(text)]


def unsupported(reply: str, sources: list[str], tolerance: float = 0.03) -> list[str]:
    """sources에 없는 금액·비율을 돌려준다. "약 2억 7천만 원" 정도의 반올림은 허용한다."""
    source = "\n".join(sources)
    amounts = [value for _, value in find_money(source)]
    percents = [value for _, value in find_percents(source)]
    bad = [
        text
        for text, value in find_money(reply)
        if not any(abs(value - ok) <= ok * tolerance for ok in amounts)
    ]
    bad += [
        text
        for text, value in find_percents(reply)
        if not any(abs(value - ok) < 0.05 for ok in percents)
    ]
    return bad
