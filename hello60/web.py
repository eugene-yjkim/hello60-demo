"""웹 서버. 입력과 대화는 저장하지 않고, 요청에 담겨 온 것만 쓰고 버린다."""

import base64
import binascii
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import anthropic
import openai
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .face import PhotoRejected, age_to_60
from .numbers import won
from .persona import OPENERS, FutureSelf
from .simulator import Allocation, Assumptions, Change, Profile, compare
from .voice import speak

STATIC = Path(__file__).parent / "static"
ENV_FILE = Path(__file__).parent.parent / ".env"
MAN = 10_000
log = logging.getLogger("hello60")
app = FastAPI(title="Hello60", docs_url=None, redoc_url=None, openapi_url=None)

Amount = Annotated[int, Field(ge=0, le=1_000_000)]  # 만 원


class Life(BaseModel):
    """금액 단위는 만 원."""

    age: int
    income: Amount
    saving: Amount
    savings_balance: Amount = 0
    pension_balance: Amount = 0
    pension_allocation: Allocation = Allocation.DEPOSIT
    extra: Amount = 10
    switch_to_invested: bool = True

    def to_domain(self) -> tuple[Profile, Change]:
        profile = Profile(
            age=self.age,
            monthly_income=self.income * MAN,
            monthly_saving=self.saving * MAN,
            savings_balance=self.savings_balance * MAN,
            pension_balance=self.pension_balance * MAN,
            pension_allocation=self.pension_allocation,
        )
        change = Change(
            self.extra * MAN, Allocation.INVESTED if self.switch_to_invested else None
        )
        change.apply(profile)  # 저축이 소득을 넘지 않는지 확인
        return profile, change


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    life: Life
    who: Literal["as_is", "changed"]
    history: list[Message] = Field(default=[], max_length=40)
    text: str = Field(min_length=1, max_length=500)


class FaceRequest(BaseModel):
    age: int = Field(ge=19, le=59)
    who: Literal["as_is", "changed"]
    consent: Literal[True]  # 외부 전송에 동의하지 않으면 요청 자체를 받지 않는다
    image: str = Field(max_length=4_000_000)  # base64 JPEG


class VoiceRequest(BaseModel):
    who: Literal["as_is", "changed"]
    voice: Literal["high", "low"]
    text: str = Field(min_length=1, max_length=2000)


@lru_cache
def get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(timeout=60)


def get_openai() -> openai.OpenAI:
    load_dotenv(ENV_FILE)
    if not os.environ.get("OPENAI_API_KEY"):
        raise HTTPException(503, "사진과 목소리 기능이 아직 연결되지 않았어요. 지금은 그림과 글로 만나요.")
    # 재시도하면 요금이 두 번 나갈 수 있어서 자동으로는 다시 하지 않는다
    return openai.OpenAI(timeout=150, max_retries=0)


def _domain(life: Life) -> tuple[Profile, Change]:
    try:
        return life.to_domain()
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/compare")
def compare_lives(life: Life) -> dict:
    profile, change = _domain(life)
    assumptions = Assumptions()
    result = compare(profile, change, assumptions)

    def view(who: str) -> dict:
        cases = result[who]["at_60"]
        return {
            "opener": OPENERS[who],
            **{
                case: {
                    "real": row["real"],
                    "real_text": won(row["real"]),
                    "monthly_text": won(row["monthly_spending"]),
                }
                for case, row in cases.items()
            },
        }

    percent = "{:.1%}".format
    return {
        "as_is": view("as_is"),
        "changed": view("changed"),
        "assumptions": {
            "inflation": percent(assumptions.inflation),
            "deposit": percent(assumptions.deposit.base),
            "invested": percent(assumptions.invested.base),
            "invested_low": percent(assumptions.invested.low),
            "invested_high": percent(assumptions.invested.high),
            "until": assumptions.spend_until_age,
        },
    }


@app.post("/api/chat")
def chat(
    request: ChatRequest, client: Annotated[anthropic.Anthropic, Depends(get_client)]
) -> dict:
    profile, change = _domain(request.life)
    expected = ["user", "assistant"] * (len(request.history) // 2)
    if [m.role for m in request.history] != expected:
        raise HTTPException(422, "대화 순서가 올바르지 않습니다")
    me = FutureSelf(
        profile, change, request.who, client=client,
        history=[m.model_dump() for m in request.history],
    )
    try:
        return {"reply": me.reply(request.text)}
    except anthropic.RateLimitError:
        raise HTTPException(503, "지금 통화가 몰려 있어요. 잠시 뒤에 다시 보내주세요.") from None
    except (anthropic.APIError, TypeError) as error:  # TypeError: 로그인 정보가 없을 때
        log.error("Claude 호출 실패: %s", type(error).__name__)
        raise HTTPException(502, "통화가 잠깐 끊겼어요. 다시 보내주세요.") from None


@app.post("/api/face")
def face(
    request: FaceRequest, client: Annotated[openai.OpenAI, Depends(get_openai)]
) -> dict:
    try:
        photo = base64.b64decode(request.image, validate=True)
    except binascii.Error:
        photo = b""
    if not photo.startswith(b"\xff\xd8\xff"):
        raise HTTPException(422, "사진을 읽지 못했어요. 다른 사진으로 해주세요.")
    try:
        aged = age_to_60(client, photo, request.age, request.who)
    except PhotoRejected:
        raise HTTPException(
            422, "이 사진은 바꿀 수 없었어요. 얼굴이 잘 보이는 다른 사진으로 해주세요."
        ) from None
    except openai.APITimeoutError:
        raise HTTPException(504, "얼굴을 그리는 데 너무 오래 걸렸어요. 다시 시도해주세요.") from None
    except openai.APIError as error:
        log.error("OpenAI 호출 실패: %s %s", type(error).__name__, error.code)
        raise HTTPException(502, "얼굴을 그리지 못했어요. 잠시 뒤 다시 시도해주세요.") from None
    return {"image": "data:image/jpeg;base64," + base64.b64encode(aged).decode()}


@app.post("/api/voice")
def voice(
    request: VoiceRequest, client: Annotated[openai.OpenAI, Depends(get_openai)]
) -> Response:
    try:
        audio = speak(client, request.text, request.who, request.voice)
    except openai.APIError as error:
        log.error("음성 만들기 실패: %s", type(error).__name__)
        raise HTTPException(502, "목소리를 만들지 못했어요.") from None
    return Response(audio, media_type="audio/mpeg")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
