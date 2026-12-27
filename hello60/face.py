"""사용자 사진을 60세 얼굴로 바꾼다. 사진은 OpenAI로 보내고, 우리 쪽에는 저장하지 않는다."""

import base64

import openai

MODEL = "gpt-image-2.6-sunburst"  # OpenAI 문서: 편집 정밀도가 중요할 때

_PROMPT = """\
Edit this photo so the same person, now about {age} years old, looks about 60 years old.
Identity comes first: keep the face shape, eyes, nose, mouth, skin tone, moles, glasses and \
gender presentation, so that the person instantly recognises themselves.
Make them unmistakably about 60, not 50: clear crow's feet, smile lines, fine lines on the forehead \
and neck, a softer jawline, slightly thinner lips, and hair that is mostly salt-and-pepper grey.
{scene}
In every version they are healthy, well groomed and dignified. Never frail, ill, dirty or poor-looking.
Photorealistic head-and-shoulders portrait, facing the camera, face centred in the upper half with \
some space above the hair, background softly out of focus. No text, no logos, no frame, no other people."""

# 얼굴의 건강이나 품위가 아니라 "하루를 고를 여유"로 두 미래를 구분한다. 겁을 주지 않기 위해서다.
_SCENES = {
    "as_is": """\
Scene: an ordinary weekday at home, sitting by the kitchen window in a plain, comfortable grey-blue \
knit. Cool, overcast daylight, muted blue-grey colours. Expression: calm and thoughtful, lips closed, \
a faint wistful half-smile, as if thinking "I wish I had looked into it a little earlier".""",
    "changed": """\
Scene: an unhurried weekday walk on a seaside path, wearing a light linen jacket in a warm colour. \
Golden late-afternoon sunlight, warm colours, hair moved slightly by the breeze. Expression: relaxed \
and open, a genuine bright smile reaching the eyes, as if greeting an old friend.""",
}


class PhotoRejected(Exception):
    """사진을 바꾸면 해결될 수 있는 실패."""


def age_to_60(client: openai.OpenAI, jpeg: bytes, age: int, who: str) -> bytes:
    try:
        result = client.images.edit(
            model=MODEL,
            image=("photo.jpg", jpeg, "image/jpeg"),
            prompt=_PROMPT.format(age=age, scene=_SCENES[who]),
            size="1024x1536",
            quality="medium",
            output_format="jpeg",
        )
    except openai.BadRequestError as error:
        if error.code == "moderation_blocked" or error.type == "image_generation_user_error":
            raise PhotoRejected from error
        raise
    return base64.b64decode(result.data[0].b64_json)
