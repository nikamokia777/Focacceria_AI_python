"""A voice message becomes a text for the person to check. Nothing of it is kept, and nothing is asked by itself."""

import base64
import json
import logging

import httpx
import pytest
from sqlalchemy import func, select

from app.ai import evals_sample, usage, voice
from app.ai.db import Message, Usage

WEBM, MP4, OGG = b"\x1a\x45\xdf\xa3sound", b"\x00\x00\x00\x1cftypiso5sound", b"OggSsound"
SAID = "რამდენი გვმართებს ნიკალას?"


def heard(text=SAID):
    return httpx.Response(200, json={"status": "completed", "usage": {"total_input_tokens": 65, "total_output_tokens": 19}, "steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}]})


@pytest.fixture
def google(ai):
    """Google's answers one after another; what it was sent."""
    class Google:
        answers, sent, keys = [], [], []

    g = Google()
    g.answers, g.sent, g.keys = [], [], []

    def answer(request):
        assert str(request.url) == voice.URL
        g.sent.append(json.loads(request.content))
        g.keys.append(request.headers["x-goog-api-key"])
        a = g.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    ai.http = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    return g


async def speak(who, sound=WEBM, **more):
    return await who.post("/api/assistant/voice", params={"lang": "ka"}, content=sound, **more)


async def test_a_recording_becomes_a_text_and_nothing_is_kept_or_asked(people, ai, google, script, caplog):
    google.answers = [heard("  " + SAID + "\n")]
    with caplog.at_level(logging.INFO):
        r = await speak(people[0])
    assert r.status_code == 200 and r.json() == {"text": SAID} and r.headers["cache-control"] == "no-store"
    sent = google.sent[0]
    assert sent["store"] is False and sent["model"] == "gemini-transcribe-1"
    assert base64.b64decode(sent["input"][0]["data"]) == WEBM and sent["input"][0]["mime_type"] == "audio/webm"
    assert sent["generation_config"]["transcription_config"]["language_codes"] == ["ka-GE"]
    assert not script.calls and SAID not in caplog.text
    async with ai.db.sessions() as s:
        assert (await s.execute(select(func.count()).select_from(Message))).scalar() == 0
        u = (await s.execute(select(Usage))).scalars().one()
    assert (u.kind, u.model, u.input_tokens, u.output_tokens) == ("voice", "gemini-transcribe-1", 65, 19) and float(u.usd) == pytest.approx(0.000224, abs=2e-6)


@pytest.mark.parametrize("sound,kind", [(WEBM, "audio/webm"), (MP4, "audio/mp4"), (OGG, "audio/ogg")])
def test_every_phones_recording_is_known_by_its_first_bytes(sound, kind):
    assert voice.kind_of(sound) == kind


async def test_what_is_no_recording(people, google):
    for sound, status, code in ((b"", 400, "empty"), (b"%PDF-1.7", 415, "type"), (WEBM + b"0" * voice.MOST_BYTES, 413, "too_big")):
        r = await speak(people[0], sound, headers={"content-type": "audio/webm"})
        assert (r.status_code, r.json()["error"]) == (status, code)
    assert not google.sent


@pytest.mark.parametrize("bad", [httpx.Response(503), httpx.ReadTimeout("slow"), httpx.Response(200, text="?")])
async def test_when_the_first_model_fails_the_other_one_listens(people, ai, google, bad):
    google.answers = [bad, heard()]
    assert (await speak(people[0])).json() == {"text": SAID}
    assert [x["model"] for x in google.sent] == ["gemini-transcribe-1", "gemini-3.5-transcribe"]
    async with ai.db.sessions() as s:
        assert (await s.execute(select(Usage.backup))).scalars().all() == [True]


async def test_silence_and_no_answer_are_said(people, google):
    google.answers = [heard(" … "), httpx.Response(500), httpx.Response(500)]
    r = await speak(people[0])
    assert (r.status_code, r.json()["error"]) == (422, "silent")
    r = await speak(people[0])
    assert (r.status_code, r.json()["error"]) == (503, "down")


async def test_the_limits(people, ai, google):
    ai.settings.AI_DAILY_BUDGET_USD = 0.0001
    await usage.record(ai, "voice", agent="voice", model="x", usd=1)
    assert (await speak(people[0])).json()["error"] == "budget"
    ai.settings.AI_DAILY_BUDGET_USD = 5
    google.answers = [heard() for _ in range(30)]
    codes = [(await speak(people[0])).status_code for _ in range(20)]
    assert codes == [200] * 19 + [429]
    assert (await speak(people[1])).status_code == 200  # counted for each person


async def test_only_who_is_signed_in_and_only_from_our_own_page(client, people, google):
    assert (await client.post("/api/assistant/voice", content=WEBM)).status_code in (401, 404)
    assert (await speak(people[0], headers={"origin": "https://evil.example"})).status_code == 403
    assert not google.sent


async def test_our_names_go_with_it_without_phones_or_people(small):
    await evals_sample.fill(small)
    got = await voice.names(small)
    goods = await small.kv.get("baseprices", "json") or await voice.load_base_prices(small)
    assert got[:3] == ["Wolt", "Glovo", "Bolt"] and len(got) <= voice.MOST_NAMES and len(set(got)) == len(got)
    assert any("ნიკალა" in x for x in got) and not any("შპს" in x for x in got)
    phones = [p["phone"] for p in goods if p.get("phone")]
    assert not any(ph in x for ph in phones for x in got)
    await small.kv.put("dash:cache:menu-base3", {"_at": 1, "products": {"1": ["მარგარიტა", "DISH", ""], "2": ["მარილი", "GOODS", "კგ"]}})
    assert "მარგარიტა" in (g := await voice.names(small)) and "მარილი" not in g
