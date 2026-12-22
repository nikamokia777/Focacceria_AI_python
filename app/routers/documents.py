"""Dashboard → „დოკუმენტები“: Wolt / Glovo / Bolt reports from Gmail, the Gmail connection, and the delivery apps' invoices."""

import re

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response

from app.core.dash import dash_router
from app.core.deps import require_login
from app.core.env import Env
from app.core.web import NO_STORE, err, get_env, ok, origin_of, read_json
from app.services import apps, docs

router = dash_router("documents")
public = APIRouter(tags=["documents"])  # Google comes back here without our login cookie being needed


def _redirect(to: str) -> Response:
    return RedirectResponse(to, status_code=302, headers=NO_STORE)


@router.get("/gmail/connect")
async def gmail_connect(request: Request, env: Env = Depends(require_login)):
    return _redirect(await docs.gmail_connect_url(env, origin_of(request, env)))


@router.post("/gmail/disconnect")
async def gmail_disconnect(env: Env = Depends(require_login)):
    return ok(await docs.gmail_disconnect(env))


@public.get("/api/gmail/callback")
async def gmail_callback(request: Request, env: Env = Depends(get_env)):
    return _redirect(await docs.gmail_callback(env, origin_of(request, env), request.query_params))


@router.get("/docs")
async def doc_list(request: Request, env: Env = Depends(require_login)):
    return ok(await docs.doc_list(env, request.query_params))


@router.post("/docs/sync")
async def doc_sync(env: Env = Depends(require_login), force: str | None = None):
    return ok(await docs.sync_docs(env, budget=40, force=force == "1"))


@router.get("/docs/file")
async def doc_file(env: Env = Depends(require_login), fid: str = "", dl: str | None = None):
    if not re.fullmatch(r"[a-f0-9]{32}", fid):
        return err("bad id")
    r = await docs.doc_file(env, fid, dl == "1")
    if not r:
        return err("not found", 404)
    return Response(r[0], headers=r[1])


@router.get("/docs/body")
async def doc_body(env: Env = Depends(require_login), id: str = ""):  # noqa: A002
    if not re.fullmatch(r"[a-zA-Z0-9]{1,64}", id):
        return err("bad id")
    data, status = await docs.doc_body(env, id)
    return ok(data, status)


async def _body(request: Request) -> dict:
    b = await read_json(request)
    return b if isinstance(b, dict) else {}


@router.post("/docs/send")
async def doc_send(request: Request, env: Env = Depends(require_login)):
    return ok(await docs.send_one(env, str((await _body(request)).get("id") or "")))


@router.post("/docs/queue")
async def doc_queue(request: Request, env: Env = Depends(require_login)):
    return ok(await docs.queue_docs(env, (await _body(request)).get("ids")))


@router.post("/docs/settings")
async def doc_settings(request: Request, env: Env = Depends(require_login)):
    return ok(await docs.save_send_settings(env, await _body(request)))


@router.get("/apps")
async def apps_list(env: Env = Depends(require_login), v: str | None = None):
    return ok(await apps.handle_apps(env, "GET", "", None, v))


@router.get("/apps/bank")
async def apps_bank(env: Env = Depends(require_login)):
    return ok(await apps.handle_apps(env, "GET", "bank"))


@router.post("/apps/parsed")
async def apps_parsed(request: Request, env: Env = Depends(require_login)):
    return ok(await apps.handle_apps(env, "POST", "parsed", await read_json(request)))
