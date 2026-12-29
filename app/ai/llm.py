"""Calls to the models. One place for: which model, repeating after a short failure, the other provider when one is down,
the daily limit and the cost.

models.ask(...) → Reply. Tests give their own `make`, so no test needs a key or the internet.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

import anthropic
from google.genai import errors as google_errors
from langchain_core.messages import BaseMessage
from pydantic import BaseModel

from app.ai import usage
from app.core.env import Env

log = logging.getLogger("focacceria.ai")
RETRIES = 2
CALL_SECONDS = 40
SLOW, REST = 15, 60  # seconds: a call that failed after so long isn't repeated, and that model is asked second for a minute
Effort = Literal["low", "medium", "high"]
OnText = Callable[[str | None], Awaitable[None]]  # a piece of the answer; None = forget the pieces so far, it starts again


class ModelsDown(Exception):
    """No provider answered."""


class WrongModel(Exception):
    """The provider doesn't know this model name. Never replaced by another model by itself: the setting must be corrected."""


@dataclass
class Reply:
    text: str
    data: Any  # the filled-in schema, when one was asked for
    model: str
    message: Any = None  # as it came: with tool calls it must go back to the same provider unchanged
    backup: bool = False  # the other provider answered
    refused: bool = False  # the model declined for safety reasons


def provider(model: str) -> str:
    return "anthropic" if model.startswith("claude") else "google"


def make_chat(env: Env, model: str, effort: Effort, max_tokens: int):
    """Repeating is done here, not in the libraries, so it is counted once."""
    s = env.settings
    if provider(model) == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=model, api_key=s.ANTHROPIC_API_KEY, max_tokens=max_tokens, reasoning_effort=effort, max_retries=0, timeout=CALL_SECONDS)
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=model, api_key=s.GEMINI_API_KEY, max_output_tokens=max_tokens, thinking_level=effort, max_retries=1, timeout=CALL_SECONDS)


def _status(e: BaseException) -> int | None:
    """The HTTP status inside an error (LangChain wraps Google's errors in its own)."""
    seen = 0
    while e is not None and seen < 5:
        for name in ("status_code", "code"):
            v = getattr(e, name, None)
            if isinstance(v, int):
                return v
        e, seen = e.__cause__ or e.__context__, seen + 1
    return None


def _is_model_error(e: Exception) -> bool:
    # by name: Google's library uses httpx2, whose errors are not httpx's
    if any(c.__name__ == "TransportError" for c in type(e).__mro__) or isinstance(e, TimeoutError | anthropic.APIConnectionError) or isinstance(e, anthropic.APIError | google_errors.APIError):
        return True
    return type(e).__module__.startswith("langchain") or _status(e) is not None


def _short_failure(e: Exception) -> bool:
    status = _status(e)
    return status in (408, 409, 425, 429) or (status or 0) >= 500 or status is None


class Models:
    def __init__(self, env: Env, make=make_chat, pause: float = 1.0):
        self.env, self.make, self.pause = env, make, pause
        self.slow: dict[str, float] = {}  # model → until when the other one is asked first

    def _has_key(self, model: str) -> bool:
        s = self.env.settings
        return bool(s.ANTHROPIC_API_KEY if provider(model) == "anthropic" else s.GEMINI_API_KEY)

    async def ask(self, kind: Literal["fast", "smart", "read"], agent: str, messages: list[BaseMessage] | Callable[[str], list[BaseMessage]], *, user_id: int | None = None,
                  schema: type[BaseModel] | None = None, effort: Effort = "low", max_tokens: int = 2000, on_text: OnText | None = None,
                  tools: list[dict] | None = None, last: bool = False) -> Reply:
        """agent: whose call it is, for the cost page. messages: a list, or a function that gives the list for a model's name.
        tools: what the model may ask for; last: now it must answer without them. Raises usage.NoBudget, ModelsDown or WrongModel."""
        s = self.env.settings
        first, other = {"fast": (s.AI_MODEL_FAST, s.AI_MODEL_SMART), "smart": (s.AI_MODEL_SMART, s.AI_MODEL_FAST), "read": (s.AI_MODEL_READ, s.AI_MODEL_READ_BACKUP)}[kind]
        tries = sorted((m for m in dict.fromkeys([first, other]) if self._has_key(m)), key=lambda m: self.slow.get(m, 0) > time.monotonic())
        for model in tries:
            for attempt in range(RETRIES + 1):
                await usage.check_budget(self.env)
                started = time.monotonic()
                try:
                    async with asyncio.timeout(CALL_SECONDS + 5):
                        said = messages(model) if callable(messages) else messages
                        msg, data = await self._call(model, said, schema, effort, max_tokens, on_text, tools, last)
                except Exception as e:
                    if not _is_model_error(e):
                        raise
                    log.warning("%s: %s failed (%s, status %s, try %s)", agent, model, type(e).__name__, _status(e), attempt + 1)
                    if on_text:
                        await on_text(None)
                    if _status(e) == 404:
                        raise WrongModel(model) from e
                    if time.monotonic() - started > SLOW:
                        self.slow[model] = time.monotonic() + REST
                        break  # another long wait would leave no time for the other provider
                    if not _short_failure(e) or attempt == RETRIES:
                        break
                    await asyncio.sleep(self.pause * 2**attempt)
                    continue
                backup = model != first
                await self._record(msg, model, agent, user_id, backup, int((time.monotonic() - started) * 1000))
                meta = msg.response_metadata or {}
                refused = meta.get("stop_reason") == "refusal" or meta.get("finish_reason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST")
                empty = tools and not msg.tool_calls and not str(msg.text).strip()
                if (schema and data is None or empty) and not refused:
                    log.warning("%s: %s gave an empty answer or one that doesn't fit the form (try %s)", agent, model, attempt + 1)
                    if attempt == RETRIES:
                        break
                    continue
                return Reply(text=str(msg.text), data=data, model=model, message=msg, backup=backup, refused=refused)
        raise ModelsDown

    async def _call(self, model, messages, schema, effort, max_tokens, on_text, tools=None, last=False):
        chat = self.make(self.env, model, effort, max_tokens)
        if tools:
            none = {"type": "none"} if provider(model) == "anthropic" else "none"
            chat = chat.bind_tools(tools, **({"tool_choice": none} if last else {}))
        if schema:
            out = await chat.with_structured_output(schema, method="json_schema", include_raw=True).ainvoke(messages)
            return out["raw"], out["parsed"]
        if not on_text:
            return await chat.ainvoke(messages), None
        whole = None
        async for part in chat.astream(messages):
            whole = part if whole is None else whole + part
            if text := str(part.text):  # only the answer; thinking blocks are not text
                await on_text(text)
        if whole is None:
            raise TimeoutError("an empty answer")
        return whole, None

    async def _record(self, msg, model, agent, user_id, backup, ms) -> None:
        u = msg.usage_metadata or {}
        d = u.get("input_token_details") or {}
        tokens = {"input_tokens": u.get("input_tokens", 0), "cached_tokens": d.get("cache_read") or 0, "output_tokens": u.get("output_tokens", 0)}
        written = (d.get("cache_creation") or 0) + (d.get("ephemeral_5m_input_tokens") or 0) + (d.get("ephemeral_1h_input_tokens") or 0)
        usd = usage.cost(model, tokens["input_tokens"], tokens["cached_tokens"], written, tokens["output_tokens"])
        await usage.record(self.env, "call", user_id=user_id, agent=agent, model=model, usd=usd, ms=ms, backup=backup, **tokens)
