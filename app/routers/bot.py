"""The Telegram bot's addresses, the status check, and the WhatsApp links from History / Mistakes."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.deps import require_login
from app.core.env import Env
from app.core.web import err, get_env, ok, origin_of, read_json
from app.integrations.rsge import check_service_user
from app.services import telegram
from app.services.auth import password_is_set

router = APIRouter(tags=["telegram"])


@router.get("/api/status")
async def status(env: Env = Depends(require_login)):
    """Which parts are configured (no secrets). Shown in Settings; needs the login."""
    s = env.settings
    out = {"gemini": bool(s.GEMINI_API_KEY), "storage": True, "telegramBot": bool(s.TELEGRAM_BOT_TOKEN),
           "rsgeCredentials": bool(s.RSGE_SERVICE_USER and s.RSGE_SERVICE_PASSWORD), "rsgeLogin": None, "ceoRegistered": None, "passwordSet": None}
    if out["rsgeCredentials"]:
        try:
            out["rsgeLogin"] = (await check_service_user(env))["ok"]
        except Exception as e:  # noqa: BLE001
            out["rsgeLogin"] = False
            out["rsgeError"] = str(e)
    out["ceoRegistered"] = bool(await telegram.ceo_chat_id(env))
    out["passwordSet"] = await password_is_set(env)
    return ok(out)


@router.api_route("/api/telegram-setup", methods=["GET", "POST"])
async def telegram_setup(request: Request, env: Env = Depends(require_login)):
    """Connect the Telegram bot to this app (run once). Bug 3 fixed: needs the login, and uses PUBLIC_URL when it is set."""
    if not env.settings.TELEGRAM_BOT_TOKEN:
        return err("TELEGRAM_BOT_TOKEN is not set.", 500)
    result = await telegram.setup_webhook(env, origin_of(request, env))
    return ok(result, 200 if result.get("ok") else 502)


@router.post("/telegram-webhook")
async def telegram_webhook(request: Request, env: Env = Depends(get_env)):
    """Telegram delivers group messages and button taps here. The answer goes back at once; the slow work (AI, rs.ge) runs after."""
    if not env.settings.TELEGRAM_BOT_TOKEN:
        return err("Bot is not configured", 503)
    if request.headers.get("x-telegram-bot-api-secret-token") != await telegram.webhook_secret(env):
        return err("Forbidden", 403)
    update = await read_json(request)
    if update:
        env.run_later(telegram.handle_update(env, update, origin_of(request, env)))
    return ok({"ok": True})


@router.get("/wa/{token}/{kind}")
@router.get("/wa/{token}/{kind}/", include_in_schema=False)
async def whatsapp(token: str, kind: str, env: Env = Depends(get_env)):
    """Opens WhatsApp with the message already written (accountant "a" / distributor "d") and records that it was sent."""
    if kind not in ("a", "d"):
        return err("Not found", 404)
    code, body = await telegram.whatsapp_link(env, token, kind)
    if code == 302:
        return RedirectResponse(body, status_code=302, headers={"Cache-Control": "no-store"})
    return HTMLResponse(body, status_code=code)
