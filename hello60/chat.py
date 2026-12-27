"""터미널에서 60세의 나와 대화한다: python -m hello60.chat --who changed"""

import argparse

import anthropic

from .persona import OPENERS, FutureSelf
from .simulator import Allocation, Change, Profile


def main() -> None:
    parser = argparse.ArgumentParser(description="60세의 나와 대화하기 (금액은 만 원 단위)")
    parser.add_argument("--who", choices=["as_is", "changed"], default="as_is")
    parser.add_argument("--age", type=int, default=28)
    parser.add_argument("--income", type=int, default=300, help="월소득")
    parser.add_argument("--saving", type=int, default=50, help="월 저축")
    parser.add_argument("--savings-balance", type=int, default=1000, help="모아둔 돈")
    parser.add_argument("--pension-balance", type=int, default=300, help="퇴직연금 잔액")
    parser.add_argument("--extra", type=int, default=10, help="작은 변화: 매달 더 저축할 돈")
    args = parser.parse_args()

    man = 10_000
    try:
        profile = Profile(
            age=args.age,
            monthly_income=args.income * man,
            monthly_saving=args.saving * man,
            savings_balance=args.savings_balance * man,
            pension_balance=args.pension_balance * man,
        )
        change = Change(args.extra * man, Allocation.INVESTED)
        me = FutureSelf(profile, change, args.who)
    except ValueError as error:
        parser.error(str(error))

    print(me.facts)
    print("\n60세의 나와 연결됐습니다. AI가 만든 가상의 대화이며 투자 권유가 아닙니다. (끝내기: 빈 줄)\n")
    print(f"60세의 나: {OPENERS[args.who]}\n")
    while text := _read():
        try:
            print(f"60세의 나: {me.reply(text)}\n")
        except anthropic.AuthenticationError:
            print("로그인이 필요합니다: `ant auth login` 또는 ANTHROPIC_API_KEY 설정")
            return
        except anthropic.RateLimitError:
            print("요청이 많습니다. 잠시 뒤 다시 말을 걸어주세요.\n")
        except anthropic.APIStatusError as error:
            print(f"답을 받지 못했습니다 ({error.status_code}).\n")
        except anthropic.APIConnectionError:
            print("인터넷 연결을 확인해주세요.\n")


def _read() -> str:
    try:
        return input("나: ").strip()
    except EOFError:
        return ""


if __name__ == "__main__":
    main()
