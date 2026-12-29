"""A voice message → text. The person reads and corrects the text, and only then sends it as a question (web/assistant.js).

The recording is never kept: not here, and with store=false not at Google either (it would keep it for 55 days).
The names of our suppliers, products and dishes go with it, so they are written the way the app writes them.
"""

import base64
import logging
import re
import time

from app.ai import usage
from app.core.env import Env
from app.services.store import load_base_prices

log = logging.getLogger("focacceria.ai")
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MOST_BYTES = 5 * 1024 * 1024  # two minutes are under 2 MB on every phone
SECONDS = 20
MOST_NAMES = 100  # more make the hearing worse, not better
APPS = ["Wolt", "Glovo", "Bolt", "Syrve", "MyStorage", "PriceCheck", "Excel", "Word", "PDF"]
FORMS = re.compile(r"\b(?:შპს|სს|ი/მ|ინდმეწარმე|LLC|LTD)\b\.?|[„“”\"«»]", re.I)


class NotHeard(Exception):
    """code: empty · type · silent · down"""


def kind_of(data: bytes) -> str | None:
    """What the recording is, by its first bytes: what the browser says about it is not believed."""
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm"  # Chrome, Edge, Android, Firefox
    if data[4:8] == b"ftyp":
        return "audio/mp4"  # iPhone, Safari
    return "audio/ogg" if data[:4] == b"OggS" else None


async def names(env: Env) -> list[str]:
    """Suppliers, dishes and products, the most useful first. Only what is saved already: nobody waits for Syrve here."""
    goods = await load_base_prices(env)
    menu = ((await env.kv.get("dash:cache:menu-base3", "json")) or {}).get("products") or {}
    dishes = [p[0] for p in menu.values() if isinstance(p, list) and len(p) > 1 and p[1] == "DISH"]
    found = [*APPS, *dict.fromkeys(p.get("supplier") or "" for p in goods), *dishes[:40], *(p.get("name") or "" for p in goods), *dishes[40:]]
    clean = (re.sub(r"\s+", " ", FORMS.sub(" ", str(x))).strip()[:60] for x in found)
    return list(dict.fromkeys(x for x in clean if len(x) > 2))[:MOST_NAMES]


async def to_text(env: Env, data: bytes, lang: str, user_id: int) -> str:
    """Raises NotHeard or usage.NoBudget."""
    if not data:
        raise NotHeard("empty")
    kind = kind_of(data)
    if not kind:
        raise NotHeard("type")
    s = env.settings
    config = {"language_codes": ["en-US", "ka-GE"] if lang == "en" else ["ka-GE"], "custom_vocabulary": await names(env)}
    body = {"store": False, "input": [{"type": "audio", "data": base64.b64encode(data).decode(), "mime_type": kind}], "generation_config": {"transcription_config": config}}
    for model in dict.fromkeys([s.AI_MODEL_VOICE, s.AI_MODEL_VOICE_BACKUP]):
        if not model or not s.GEMINI_API_KEY:
            continue
        await usage.check_budget(env)
        started = time.monotonic()
        try:
            r = await env.http.post(URL, json={"model": model, **body}, headers={"x-goog-api-key": s.GEMINI_API_KEY}, timeout=SECONDS)
            if r.status_code != 200:
                raise ValueError(f"HTTP {r.status_code}")
            got = r.json()
            text = " ".join(c["text"].strip() for step in got.get("steps") or [] if step.get("type") == "model_output" for c in step.get("content") or [] if c.get("text"))
        except Exception as e:  # noqa: BLE001 — the next model is asked; the text of the error is not logged, it could hold what was said
            log.warning("voice: %s failed (%s)", model, e if type(e) is ValueError else type(e).__name__)
            continue
        used = got.get("usage") or {}
        said, wrote = int(used.get("total_input_tokens") or 0), int(used.get("total_output_tokens") or 0)
        await usage.record(env, "voice", user_id=user_id, agent="voice", model=model, input_tokens=said, output_tokens=wrote, usd=usage.cost(model, said, output=wrote),
                           ms=int((time.monotonic() - started) * 1000), backup=model != s.AI_MODEL_VOICE)
        text = re.sub(r"\s+", " ", text).strip()
        if not re.search(r"\w", text):
            raise NotHeard("silent")
        return text
    raise NotHeard("down")
