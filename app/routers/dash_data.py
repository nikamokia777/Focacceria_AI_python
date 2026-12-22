"""Dashboard typed data (fixed costs, variable costs, ratings, tasks, staff …) and the PDF files of fixed-cost providers.

GET  /api/dash/data/<key>  → { value, at }
PUT  /api/dash/data/<key>  { value, loadedAt? }
POST /api/dash/files?name=…   body = the PDF itself → { id, name, size, at }
GET  /api/dash/files/<id>[?name=…]   ·   DELETE /api/dash/files/<id>
"""

import re
import secrets
from urllib.parse import quote

from fastapi import Depends, Request
from fastapi.responses import Response

from app.core.dash import dash_router
from app.core.deps import require_login
from app.core.env import Env
from app.core.js import now_iso
from app.core.kv import dumps
from app.core.web import err, ok, read_json
from app.services.bank import bump_version

router = dash_router("dashboard data")

# staff = { employees: [...], ignored: [...], shifts: [...] } (Employees tab); delivery: the apps' commission %;
# newdishes: dishes planned in the Menu tab; recipenames: names typed for the Word recipe cards
DATA_KEYS = ["fixed", "variable", "ratings", "tasks", "staff", "delivery", "newdishes", "recipenames"]
FILE_PREFIX = "dash:file:"
FILE_MAX = 10 * 1024 * 1024


def file_name(s) -> str:
    t = re.sub(r"[\x00-\x1f\\/:*?\"<>|]+", " ", str(s or ""))
    return re.sub(r"\s+", " ", t).strip()[:120] or "file.pdf"


@router.get("/data/{key}")
async def get_data(key: str, env: Env = Depends(require_login)):
    if key not in DATA_KEYS:
        return err("Not found", 404)
    return ok({"value": await env.kv.get("dash:data:" + key, "json"), "at": now_iso()})


@router.put("/data/{key}")
async def put_data(key: str, request: Request, env: Env = Depends(require_login)):
    if key not in DATA_KEYS:
        return err("Not found", 404)
    body = await read_json(request)
    if not isinstance(body, dict) or "value" not in body:
        return err("Expected { value }")
    kv_key = "dash:data:" + key
    text = dumps(body["value"])
    if len(text) > 1_000_000:
        return err("Too much data")
    if key == "tasks":
        # The Telegram bot adds tasks while a page may be open with an older list: keep what the bot added or
        # changed after that page loaded (body.loadedAt). Done under the key's lock, so nothing is lost.
        await env.kv.update(kv_key, lambda current: keep_bot_tasks(current, body), kind="json")
    else:
        await env.kv.put(kv_key, text)
    if key == "staff":
        await bump_version(env)  # Debts leaves employees' salaries out
    return ok({"ok": True})


def keep_bot_tasks(current, body: dict):
    value = body["value"]
    lst = value.get("overall") if isinstance(value, dict) else None
    since = str(body.get("loadedAt") or "")
    if isinstance(lst, list) and since:
        by_id = {x.get("id"): x for x in lst if isinstance(x, dict)}
        for c in (current or {}).get("overall") or [] if isinstance(current, dict) else []:
            if not isinstance(c, dict) or not c.get("botAt") or c["botAt"] <= since:
                continue
            mine = by_id.get(c.get("id"))
            if not mine:
                lst.append(c)
            elif c["botAt"] > (mine.get("botAt") or ""):
                mine["note"] = c.get("note")
                mine["botAt"] = c["botAt"]
    return value if value is not None else "null"


@router.post("/files")
async def upload_file(request: Request, env: Env = Depends(require_login)):
    try:
        length = int(request.headers.get("content-length") or 0)
    except ValueError:
        length = 0
    if length > FILE_MAX:
        return err("too_big", 413, max=FILE_MAX)
    data = await request.body()
    if not data:
        return err("empty")
    if len(data) > FILE_MAX:
        return err("too_big", 413, max=FILE_MAX)
    if data[:5] != b"%PDF-":
        return err("not_pdf", 415)
    meta = {"name": file_name(request.query_params.get("name")), "size": len(data), "at": now_iso()}
    fid = secrets.token_hex(16)
    await env.kv.put(FILE_PREFIX + fid, data, meta=meta)
    return ok({"id": fid, **meta})


def _check_id(fid: str):
    return None if re.fullmatch(r"[a-f0-9]{32}", fid) else err("bad id")


@router.get("/files/{fid}")
async def get_file(fid: str, request: Request, env: Env = Depends(require_login)):
    if bad := _check_id(fid):
        return bad
    data, meta = await env.kv.get_with_meta(FILE_PREFIX + fid, "bytes")
    if not data:
        return err("not found", 404)
    name = file_name(request.query_params.get("name") or (meta or {}).get("name"))
    return Response(data, headers={"Content-Type": "application/pdf", "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                                   "Content-Disposition": f"inline; filename=\"file.pdf\"; filename*=UTF-8''{quote(name, safe='')}"})


@router.delete("/files/{fid}")
async def delete_file(fid: str, env: Env = Depends(require_login)):
    if bad := _check_id(fid):
        return bad
    await env.kv.delete(FILE_PREFIX + fid)
    return ok({"ok": True})
