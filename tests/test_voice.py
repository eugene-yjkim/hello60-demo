from types import SimpleNamespace

import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

from hello60.web import app, get_openai

BODY = {"who": "as_is", "voice": "high", "text": "잘 지내?"}


def post(body, error=None):
    calls = []

    def create(**request):
        calls.append(request)
        if error:
            raise error
        return SimpleNamespace(content=b"mp3")

    fake = SimpleNamespace(audio=SimpleNamespace(speech=SimpleNamespace(create=create)))
    app.dependency_overrides[get_openai] = lambda: fake
    try:
        return TestClient(app).post("/api/voice", json=body), calls
    finally:
        app.dependency_overrides.clear()


def test_reply_becomes_audio():
    response, calls = post(BODY)
    assert response.content == b"mp3"
    assert response.headers["content-type"] == "audio/mpeg"
    assert calls[0]["input"] == "잘 지내?"


def test_two_lives_sound_different():
    moods = [post(BODY | {"who": who})[1][0]["instructions"] for who in ("as_is", "changed")]
    assert moods[0] != moods[1]


@pytest.mark.parametrize("patch", [{"voice": "celebrity"}, {"text": ""}, {"text": "가" * 2001}])
def test_bad_requests_are_not_sent(patch):
    response, calls = post(BODY | patch)
    assert response.status_code == 422 and calls == []


def test_failure_lets_the_page_fall_back():
    error = openai.APIConnectionError(request=httpx2.Request("POST", "https://example.test"))
    assert post(BODY, error)[0].status_code == 502
