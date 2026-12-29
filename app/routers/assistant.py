"""The management assistant's chat panel (web/assistant.js). All of it answers 404 while AI_ENABLED is false.

POST   /api/assistant/chat                    { question, thread_id?, page, tab, lang } → a stream of events (app/ai/chat.py)
GET    /api/assistant/threads                 → { threads }          only the person's own
GET    /api/assistant/threads/<id>            → { messages }
DELETE /api/assistant/threads/<id>
GET    /api/assistant/nav                     → { items }            the places this role may see
GET    /api/assistant/actions                 → { actions }          waiting for this person's decision
POST   /api/assistant/actions/<id>/approve    → { action };  /reject the same. 409 { error, action } when somebody was first
POST   /api/assistant/feedback                { message_id, value: 1 | -1, comment? }
GET    /api/assistant/files/<id>/<kind>       → the file (excel, word, pdf), only for the person who asked for it
POST   /api/assistant/voice?lang=             the recording itself → { text }, which the person checks before asking. The sound is not kept
POST   /api/assistant/uploads?lang=&name=     a photo, PDF, Excel or CSV itself → what was read, for the person to check. The file is not kept
GET    /api/assistant/usage                   → this month's cost, only for the CEO
"""

import asyncio
from contextlib import aclosing
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response, StreamingResponse

from app.core.deps import require_login
from app.core.env import Env
from app.core.kv import dumps
from app.core.web import NO_STORE, ApiError, ok, read_json


async def enabled(request: Request, env: Env = Depends(require_login)) -> Env:
    if not env.ai:
        raise ApiError("Not found", 404)
    if request.method != "GET":
        # a browser always says which site a change comes from; another site must not use the person's login
        host = urlsplit(request.headers.get("origin") or "").netloc
        if not host or host not in {request.headers.get("host"), urlsplit(env.settings.PUBLIC_URL).netloc}:
            raise ApiError("forbidden", 403)
    return env


router = APIRouter(prefix="/api/assistant", tags=["assistant"])


async def _body(request: Request) -> dict:
    body = await read_json(request)
    return body if isinstance(body, dict) else {}


@router.post("/chat")
async def chat_(request: Request, env: Env = Depends(enabled)):
    from app.ai import chat

    user = request.state.user
    try:
        q = await chat.prepare(env, user, await _body(request))
    except chat.Refused as e:
        raise ApiError(str(e), {"limit": 429, "busy": 409}.get(str(e), 400)) from None

    async def stream():
        async with aclosing(chat.ask(env, user, q)) as events:  # Stop in the panel ends the work here at once
            async for event, data in events:
                yield f"event: {event}\ndata: {dumps(data)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={**NO_STORE, "X-Accel-Buffering": "no"})


@router.get("/threads")
async def threads(request: Request, env: Env = Depends(enabled)):
    from app.ai import chat

    return ok({"threads": await chat.threads(env, request.state.user)})


@router.get("/threads/{tid}")
async def thread(tid: str, request: Request, env: Env = Depends(enabled)):
    from app.ai import chat

    found = await chat.messages(env, request.state.user, tid)
    if found is None:
        raise ApiError("Not found", 404)
    return ok({"messages": found})


@router.delete("/threads/{tid}")
async def remove(tid: str, request: Request, env: Env = Depends(enabled)):
    from app.ai import chat

    if not await chat.remove(env, request.state.user, tid):
        raise ApiError("Not found", 404)
    return ok({"ok": True})


@router.get("/nav")
async def places(request: Request, env: Env = Depends(enabled)):
    from app.ai import nav

    return ok({"items": [p.public() for p in nav.for_role(request.state.user.role)]})


@router.get("/actions")
async def waiting(request: Request, env: Env = Depends(enabled)):
    from app.ai import actions

    return ok({"actions": await actions.pending(env, request.state.user)})


async def _decide(env: Env, request: Request, aid: str, yes: bool):
    from app.ai import actions

    try:
        return ok({"action": await actions.decide(env, request.state.user, aid, yes)})
    except actions.ActionError as e:
        raise ApiError(str(e), {"not_found": 404, "forbidden": 403}.get(str(e), 409), {"action": e.action} if e.action else None) from None


@router.post("/actions/{aid}/approve")
async def approve(aid: str, request: Request, env: Env = Depends(enabled)):
    return await _decide(env, request, aid, True)


@router.post("/actions/{aid}/reject")
async def reject(aid: str, request: Request, env: Env = Depends(enabled)):
    return await _decide(env, request, aid, False)


@router.post("/feedback")
async def feedback(request: Request, env: Env = Depends(enabled)):
    from app.ai import chat

    b = await _body(request)
    if not await chat.rate(env, request.state.user, b.get("message_id"), b.get("value"), b.get("comment")):
        raise ApiError("Not found", 404)
    return ok({"ok": True})


@router.get("/files/{fid}/{kind}")
async def file(fid: str, kind: str, request: Request, env: Env = Depends(enabled)):
    from app.ai import files

    content = await files.content_of(env, request.state.user, fid)
    if not content or kind not in files.formats(content):
        raise ApiError("Not found", 404)
    f = await asyncio.to_thread(files.make, content, kind)
    return Response(f.data, media_type=f.type, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                                                        "Content-Disposition": f"attachment; filename=\"file.{files.EXT[kind]}\"; filename*=UTF-8''{quote(f.name, safe='')}"})


HEARD = {"empty": 400, "type": 415, "silent": 422, "down": 503}


@router.post("/voice")
async def voice_(request: Request, env: Env = Depends(enabled)):
    from app.ai import chat, usage, voice

    user = request.state.user
    try:
        await chat.count(env, user.id, "voice")
    except chat.Refused:
        raise ApiError("limit", 429) from None
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > voice.MOST_BYTES:
            raise ApiError("too_big", 413)
    try:
        return ok({"text": await voice.to_text(env, bytes(data), "en" if request.query_params.get("lang") == "en" else "ka", user.id)})
    except voice.NotHeard as e:
        raise ApiError(str(e), HEARD[str(e)]) from None
    except usage.NoBudget:
        raise ApiError("budget", 503) from None


READ = {"empty": 400, "type": 415, "xls": 415, "too_big": 413, "pages": 413, "refused": 422, "down": 503}


@router.post("/uploads")
async def upload(request: Request, env: Env = Depends(enabled)):
    from app.ai import chat, uploads, usage

    user, q = request.state.user, request.query_params
    try:
        await chat.count(env, user.id, "upload")
    except chat.Refused:
        raise ApiError("limit", 429) from None
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > uploads.LARGEST:
            raise ApiError("too_big", 413)
    lang = "en" if q.get("lang") == "en" else "ka"
    try:
        kind, reading = await uploads.read(env, bytes(data), q.get("name") or "", lang, user.id)
    except uploads.NotRead as e:
        raise ApiError(str(e), READ[str(e)]) from None
    except usage.NoBudget:
        raise ApiError("budget", 503) from None
    return ok(uploads.for_panel(await uploads.save(env, user, q.get("name") or "", kind, reading), lang))


@router.get("/usage")
async def usage_(request: Request, env: Env = Depends(enabled)):
    from app.ai import usage

    if request.state.user.role != "ceo":
        raise ApiError("forbidden", 403)
    return ok(await usage.month(env))
