import base64
from types import SimpleNamespace

import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

from hello60 import web
from hello60.web import app, get_openai

JPEG = b"\xff\xd8\xff" + b"photo"
BODY = {"age": 28, "who": "as_is", "consent": True, "image": base64.b64encode(JPEG).decode()}


class FakeImages:
    def __init__(self, error=None):
        self.images = self
        self.error = error
        self.calls = []

    def edit(self, **request):
        self.calls.append(request)
        if self.error:
            raise self.error
        aged = base64.b64encode(b"aged").decode()
        return SimpleNamespace(data=[SimpleNamespace(b64_json=aged)])


def post(fake, body):
    app.dependency_overrides[get_openai] = lambda: fake
    try:
        return TestClient(app).post("/api/face", json=body)
    finally:
        app.dependency_overrides.clear()


def bad_request(code):
    response = httpx2.Response(400, request=httpx2.Request("POST", "https://example.test"))
    return openai.BadRequestError("x", response=response, body={"code": code})


def test_photo_is_aged():
    fake = FakeImages()
    response = post(fake, BODY)
    assert response.json()["image"].endswith(base64.b64encode(b"aged").decode())
    assert response.headers["cache-control"] == "no-store"
    assert fake.calls[0]["image"][1] == JPEG
    assert "28 years old" in fake.calls[0]["prompt"]


def test_two_lives_get_different_scenes():
    fake = FakeImages()
    post(fake, BODY)
    post(fake, BODY | {"who": "changed"})
    first, second = (call["prompt"] for call in fake.calls)
    assert "at home" in first and "seaside" in second
    assert all("healthy" in prompt for prompt in (first, second))


@pytest.mark.parametrize(
    "patch",
    [{"consent": False}, {"consent": None}, {"age": 60}, {"who": "rich"}, {"image": "!!"},
     {"image": base64.b64encode(b"<svg>").decode()}],
)
def test_nothing_is_sent_without_consent_or_a_real_photo(patch):
    fake = FakeImages()
    assert post(fake, BODY | patch).status_code == 422
    assert fake.calls == []


@pytest.mark.parametrize("code, status", [("moderation_blocked", 422), ("other", 502)])
def test_failures_are_explained(code, status):
    response = post(FakeImages(bad_request(code)), BODY)
    assert response.status_code == status
    assert response.json()["detail"]


def test_without_a_key_the_app_says_so(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(web, "ENV_FILE", tmp_path / "none")
    response = TestClient(app).post("/api/face", json=BODY)
    assert response.status_code == 503
