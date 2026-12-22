// worker.js — single entry point for the whole app.
//
// Open to everyone:
//   GET  /api/session          is this browser logged in? is a password set?
//   POST /api/login            { password } → login cookie
//   POST /api/logout
//   GET  /api/status           which parts are configured (no secrets)
//   GET  /api/telegram-setup   connect the Telegram bot to this app (run once)
//   POST /telegram-webhook     Telegram delivers group messages / button taps here
//   GET  /wa/<token>/<a|d>     opens WhatsApp (accountant / distributor) for a waybill
//   GET  /api/gmail/callback   Google returns here after the CEO connects Gmail (checked by a one-time state, docs.js)
//
// Password required (the CEO sets it with /password in the bot):
//   GET/POST /api/base-prices  all products
//   GET/POST /api/settings     app settings (accountant's WhatsApp number)
//   GET/POST /api/order        the current order (POST { ops: [...] })
//   GET      /api/log          History + Mistakes records
//   POST     /api/log/action   { token, action: "resolve" | "reopen" }
//   GET/POST /api/stock        the Storage tab: Syrve stock, minimums, priorities (POST { id, ... });
//                              GET ?date=YYYY-MM-DD = the end of a past day, read-only
//   GET      /api/report/usage the „რეპორტი“ tab: stock used in a period (?from&to), see usage.js
//   GET      /api/semi         the „ნახევარფაბრიკატები“ tab: semi-finished goods and their recipes, see semi.js
//   *        /api/dash/...     the Dashboard (costs, ratings, tasks, Syrve data) — see dashboard.js
//
// Everything else is served from the static files in /public.
//
// Every hour at :07 (its own cron) the Documents tab reads new Wolt / Glovo / Bolt reports from Gmail (docs.js).
// Every 15 minutes (cron in wrangler.jsonc) stock is checked against the minimums
// and the bank statements and rs.ge waybills are synced (so the Debts page
// doesn't have to), and Syrve's cost prices for the Menu tab are read in the background.

import { checkServiceUser } from "./rsge.js";
import {
  loadBasePrices, saveBasePrices, loadSettings, saveSettings, publicSettings,
  loadOrder, applyOrderOps, loadLog, patchLog,
} from "./store.js";
import { isLoggedIn, login, logout, passwordIsSet } from "./auth.js";
import { handleUpdate, handleWhatsAppLink, setupWebhook, webhookSecret } from "./telegram.js";
import { handleDashboard } from "./dashboard.js";
import { buildStock, updateStock, checkStockAlarms, scheduledStockCheck, handleMy, handleMyItem, handleMyTg, handleMyFile } from "./stock.js";
import { scheduledBankSync } from "./bank.js";
import { scheduledMenuCosts } from "./menu.js";
import { scheduledWaybills } from "./waybills.js";
import { handleUsage, handleUsageItem } from "./usage.js";
import { handleSemi } from "./semi.js";
import { handleGmailCallback, scheduledDocs, DOCS_CRON } from "./docs.js";

const JSON_HEADERS = { "Content-Type": "application/json", "Cache-Control": "no-store" };

const json = (data, status = 200, extraHeaders = {}) =>
  new Response(JSON.stringify(data), { status, headers: { ...JSON_HEADERS, ...extraHeaders } });

async function readJson(request) {
  try {
    return await request.json();
  } catch {
    return null;
  }
}

// ── Login ────────────────────────────────────────────────────────────────────

async function handleSession(request, env) {
  if (!env.STORE) return json({ authed: false, passwordSet: false, error: "no_storage" });
  const [authed, passwordSet] = await Promise.all([isLoggedIn(env, request), passwordIsSet(env)]);
  return json({ authed, passwordSet });
}

async function handleLogin(request, env) {
  if (request.method !== "POST") return json({ error: "Method not allowed" }, 405);
  if (!env.STORE) return json({ error: "no_storage" }, 503);
  const body = await readJson(request);
  const result = await login(env, request, body?.password);
  if (!result.ok) return json({ error: result.error }, result.error === "too_many" ? 429 : 401);
  return json({ ok: true }, 200, { "Set-Cookie": result.cookie });
}

async function handleLogout(request, env) {
  if (!env.STORE) return json({ ok: true });
  return json({ ok: true }, 200, { "Set-Cookie": await logout(env, request) });
}

// ── Data (password required) ─────────────────────────────────────────────────

async function handleBasePrices(request, env) {
  if (request.method === "GET") return json({ items: await loadBasePrices(env) });
  if (request.method === "POST") {
    const body = await readJson(request);
    if (!Array.isArray(body?.items)) return json({ error: "Expected { items: [...] }" }, 400);
    if (body.items.length > 5000) return json({ error: "Too many products" }, 400);
    return json({ items: await saveBasePrices(env, body.items) });
  }
  return json({ error: "Method not allowed" }, 405);
}

async function handleSettings(request, env) {
  if (request.method === "GET") return json({ settings: publicSettings(await loadSettings(env)) });
  if (request.method === "POST") {
    const body = await readJson(request);
    if (!body || typeof body.settings !== "object") return json({ error: "Expected { settings: {...} }" }, 400);
    return json({ settings: publicSettings(await saveSettings(env, body.settings)) });
  }
  return json({ error: "Method not allowed" }, 405);
}

async function handleOrder(request, env) {
  if (request.method === "GET") return json({ order: await loadOrder(env) });
  if (request.method === "POST") {
    const body = await readJson(request);
    if (!Array.isArray(body?.ops) || body.ops.length > 500) return json({ error: "Expected { ops: [...] }" }, 400);
    return json({ order: await applyOrderOps(env, body.ops) });
  }
  return json({ error: "Method not allowed" }, 405);
}

async function handleLog(request, env) {
  if (request.method !== "GET") return json({ error: "Method not allowed" }, 405);
  return json({ items: await loadLog(env) });
}

async function handleLogAction(request, env) {
  if (request.method !== "POST") return json({ error: "Method not allowed" }, 405);
  const body = await readJson(request);
  const token = String(body?.token || "");
  const action = body?.action;
  const at = new Date().toISOString();
  let updated = null;
  if (action === "resolve") {
    updated = await patchLog(env, token, (r) => (r.status === "rejected" ? { ...r, status: "resolved", resolvedAt: at } : null));
  } else if (action === "reopen") {
    updated = await patchLog(env, token, (r) => (r.status === "resolved" ? { ...r, status: "rejected", resolvedAt: null } : null));
  } else {
    return json({ error: "Unknown action" }, 400);
  }
  if (!updated) return json({ error: "not_found" }, 404);
  return json({ item: updated });
}

async function handleStock(request, env) {
  const params = new URL(request.url).searchParams;
  const fresh = params.get("fresh") === "1";
  let day = params.get("date") || "";
  if (request.method === "POST") {
    const body = await readJson(request);
    if (!body || typeof body !== "object") return json({ error: "Expected { id, ... }" }, 400);
    try {
      await updateStock(env, body);
    } catch (err) {
      if (["no_start", "bad_number", "not_found"].includes(err.message)) return json({ error: err.message }, 400);
      throw err;
    }
    day = ""; // edits are about today's stock
  } else if (request.method !== "GET") {
    return json({ error: "Method not allowed" }, 405);
  }
  const data = await buildStock(env, { fresh, day });
  data.alarmProblem = data.live ? await checkStockAlarms(env, data) : "";
  return json(data);
}

// ── Setup / health ───────────────────────────────────────────────────────────

async function handleStatus(env) {
  const status = {
    gemini: !!env.GEMINI_API_KEY,
    storage: !!env.STORE,
    telegramBot: !!env.TELEGRAM_BOT_TOKEN,
    rsgeCredentials: !!(env.RSGE_SERVICE_USER && env.RSGE_SERVICE_PASSWORD),
    rsgeLogin: null,
    ceoRegistered: null,
    passwordSet: null,
  };
  if (status.rsgeCredentials) {
    try {
      status.rsgeLogin = (await checkServiceUser(env)).ok;
    } catch (err) {
      status.rsgeLogin = false;
      status.rsgeError = err.message;
    }
  }
  if (env.STORE) {
    status.ceoRegistered = !!(env.CEO_CHAT_ID || (await env.STORE.get("ceo_chat_id")));
    status.passwordSet = await passwordIsSet(env);
  }
  return json(status);
}

async function handleTelegramSetup(request, env) {
  if (!env.TELEGRAM_BOT_TOKEN) return json({ error: "TELEGRAM_BOT_TOKEN is not set." }, 500);
  if (!env.STORE) return json({ error: "KV binding STORE is missing." }, 500);
  const result = await setupWebhook(env, new URL(request.url).origin);
  return json(result, result.ok ? 200 : 502);
}

async function handleTelegramWebhook(request, env, ctx) {
  if (request.method !== "POST") return json({ error: "Method not allowed" }, 405);
  if (!env.TELEGRAM_BOT_TOKEN || !env.STORE) return json({ error: "Bot is not configured" }, 503);
  const secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token");
  if (secret !== (await webhookSecret(env))) return json({ error: "Forbidden" }, 403);

  const update = await readJson(request);
  if (!update) return json({ ok: true });
  // Answer Telegram immediately and do the slow work (AI + rs.ge) afterwards,
  // otherwise Telegram would think the delivery failed and send it again.
  ctx.waitUntil(
    handleUpdate(env, update, new URL(request.url).origin)
      .catch((err) => console.error("telegram update failed:", err?.stack || err))
  );
  return json({ ok: true });
}

// ── Router ───────────────────────────────────────────────────────────────────

const PROTECTED = {
  "/api/base-prices": handleBasePrices,
  "/api/settings": handleSettings,
  "/api/order": handleOrder,
  "/api/log": handleLog,
  "/api/log/action": handleLogAction,
  "/api/stock": handleStock,
  "/api/stock/my": handleMy, // MyStorage: Excel stocktakes, History (stock.js / mystorage.js)
  "/api/stock/my/item": handleMyItem, // one item's MyStorage movements
  "/api/stock/my/tg": handleMyTg, // MyStorage: Telegram purchases and cooked batches
  "/api/stock/my/file": handleMyFile, // MyStorage: the uploaded Excel file of a stocktake
  "/api/report/usage": handleUsage, // „რეპორტი“ → „საქონლის ხარჯი“ (usage.js)
  "/api/report/usage/item": handleUsageItem, // one product: deliveries + dishes (usage.js)
  "/api/semi": handleSemi, // „ნახევარფაბრიკატები“: semi-finished goods with recipes (semi.js)
};

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (path === "/api/session") return handleSession(request, env);
    if (path === "/api/login") return handleLogin(request, env);
    if (path === "/api/logout") return handleLogout(request, env);
    if (path === "/api/status") return handleStatus(env);
    if (path === "/api/telegram-setup") return handleTelegramSetup(request, env);
    if (path === "/telegram-webhook") return handleTelegramWebhook(request, env, ctx);
    if (path === "/api/gmail/callback") return handleGmailCallback(request, env);

    const wa = path.match(/^\/wa\/([^/]+)\/([ad])\/?$/);
    if (wa && env.STORE) return handleWhatsAppLink(env, ctx, wa[1], wa[2]);

    const handler = PROTECTED[path];
    if (handler) {
      if (!env.STORE) return json({ error: "Shared storage is not connected (KV binding STORE is missing)." }, 503);
      if (!(await isLoggedIn(env, request))) return json({ error: "unauthorized" }, 401);
      try {
        return await handler(request, env);
      } catch (err) {
        return json({ error: err.message || "Unknown server error" }, 500);
      }
    }
    // Dashboard — same password as PriceCheck
    if (path.startsWith("/api/dash/")) {
      if (!env.STORE) return json({ error: "Shared storage is not connected (KV binding STORE is missing)." }, 503);
      if (!(await isLoggedIn(env, request))) return json({ error: "unauthorized" }, 401);
      return handleDashboard(request, env, path.slice("/api/dash/".length));
    }

    if (path.startsWith("/api/")) return json({ error: "Not found" }, 404);

    // Everything else (index.html, etc.) is served by the static assets binding
    return env.ASSETS.fetch(request);
  },

  async scheduled(event, env, ctx) {
    if (!env.STORE) return;
    // Documents: Gmail once an hour, on a cron of its own (its own ~50 outside calls, see docs.js)
    if (event.cron === DOCS_CRON) { ctx.waitUntil(scheduledDocs(env).catch((err) => console.error("docs sync failed:", err?.stack || err))); return; }
    if (env.SYRVE_URL) ctx.waitUntil(scheduledStockCheck(env).catch((err) => console.error("stock check failed:", err?.stack || err)));
    if (env.SYRVE_URL) ctx.waitUntil(scheduledMenuCosts(env).catch((err) => console.error("menu costs failed:", err?.stack || err)));
    ctx.waitUntil(scheduledBankSync(env).catch((err) => console.error("bank sync failed:", err?.stack || err)));
    ctx.waitUntil(scheduledWaybills(env).catch((err) => console.error("waybills sync failed:", err?.stack || err)));
  },
};
