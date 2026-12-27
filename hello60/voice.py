"""60세의 나의 목소리. 검사를 통과한 답만 소리로 바꾼다."""

import openai

# OpenAI가 2027-01-06에 종료한다. 그 뒤에는 화면이 기기 내장 목소리로 대신 읽는다.
MODEL = "gpt-4o-mini-tts"
VOICES = {"high": "marin", "low": "cedar"}

_STYLE = """\
한국어로 말한다. 60세쯤 된 사람이 젊은 시절의 자신과 전화하는 목소리다.
나이는 조금 낮고 차분한 톤으로만 드러내고, 노인 흉내를 내거나 떨지 않는다.
낭독하지 말고 옆에서 이야기하듯 자연스럽게, 숫자는 또박또박 말한다.
"""
_MOOD = {
    "as_is": "담담하고 솔직하다. 살짝 아쉬움이 묻어나지만 우울하지 않다. 조금 느리게.",
    "changed": "다정하고 밝다. 미소 띤 목소리로, 여유 있게.",
}


def speak(client: openai.OpenAI, text: str, who: str, voice: str) -> bytes:
    """MP3를 돌려준다."""
    return client.audio.speech.create(
        model=MODEL,
        voice=VOICES[voice],
        input=text,
        instructions=_STYLE + _MOOD[who],
        response_format="mp3",
    ).content
